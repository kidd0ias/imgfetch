import bz2
import hashlib
import lzma
import struct
from pathlib import Path
import zstandard as zstd
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

PAYLOAD_MAGIC = b"CrAU"
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_PARTITION_BYTES = 8 * 1024 * 1024 * 1024
MAX_OPERATION_BYTES = 256 * 1024 * 1024
MAX_OPERATIONS_PER_PARTITION = 200_000


def _build_payload_classes():
    file_proto = descriptor_pb2.FileDescriptorProto()
    file_proto.name = "update_metadata.proto"
    file_proto.package = "chromeos_update_engine"
    file_proto.syntax = "proto2"

    extent = file_proto.message_type.add()
    extent.name = "Extent"
    f = extent.field.add()
    f.name, f.number, f.label, f.type = "start_block", 1, 1, 4
    f = extent.field.add()
    f.name, f.number, f.label, f.type = "num_blocks", 2, 1, 4

    install_op = file_proto.message_type.add()
    install_op.name = "InstallOperation"
    op_type = install_op.enum_type.add()
    op_type.name = "Type"
    for name, num in [
        ("REPLACE", 0),
        ("REPLACE_BZ", 1),
        ("MOVE", 2),
        ("BSDIFF", 3),
        ("SOURCE_COPY", 4),
        ("SOURCE_BSDIFF", 5),
        ("REPLACE_XZ", 8),
        ("ZERO", 6),
        ("DISCARD", 7),
        ("BROTLI_BSDIFF", 10),
        ("PUFFDIFF", 9),
        ("ZUCCHINI", 11),
        ("LZ4DIFF_BSDIFF", 12),
        ("LZ4DIFF_PUFFDIFF", 13),
        ("ZSTD", 14),
    ]:
        v = op_type.value.add()
        v.name, v.number = name, num

    f = install_op.field.add()
    f.name, f.number, f.label, f.type, f.type_name = (
        "type",
        1,
        2,
        14,
        ".chromeos_update_engine.InstallOperation.Type",
    )
    f = install_op.field.add()
    f.name, f.number, f.label, f.type = "data_offset", 2, 1, 4
    f = install_op.field.add()
    f.name, f.number, f.label, f.type = "data_length", 3, 1, 4
    f = install_op.field.add()
    f.name, f.number, f.label, f.type, f.type_name = (
        "dst_extents",
        6,
        3,
        11,
        ".chromeos_update_engine.Extent",
    )
    f = install_op.field.add()
    f.name, f.number, f.label, f.type = "data_sha256_hash", 7, 1, 12

    part_info = file_proto.message_type.add()
    part_info.name = "PartitionInfo"
    f = part_info.field.add()
    f.name, f.number, f.label, f.type = "size", 1, 1, 4
    f = part_info.field.add()
    f.name, f.number, f.label, f.type = "hash", 2, 1, 12

    part_update = file_proto.message_type.add()
    part_update.name = "PartitionUpdate"
    f = part_update.field.add()
    f.name, f.number, f.label, f.type = "partition_name", 1, 2, 9
    f = part_update.field.add()
    f.name, f.number, f.label, f.type, f.type_name = (
        "new_partition_info",
        7,
        1,
        11,
        ".chromeos_update_engine.PartitionInfo",
    )
    f = part_update.field.add()
    f.name, f.number, f.label, f.type, f.type_name = (
        "operations",
        8,
        3,
        11,
        ".chromeos_update_engine.InstallOperation",
    )

    manifest = file_proto.message_type.add()
    manifest.name = "DeltaArchiveManifest"
    f = manifest.field.add()
    f.name, f.number, f.label, f.type = "block_size", 3, 1, 13
    f = manifest.field.add()
    f.name, f.number, f.label, f.type, f.type_name = (
        "partitions",
        13,
        3,
        11,
        ".chromeos_update_engine.PartitionUpdate",
    )

    pool = descriptor_pool.DescriptorPool()
    pool.Add(file_proto)
    desc = pool.FindMessageTypeByName("chromeos_update_engine.DeltaArchiveManifest")
    return message_factory.GetMessageClass(desc)


DeltaArchiveManifest = _build_payload_classes()


class PayloadError(Exception):
    pass


async def read_payload_manifest(zip_reader, payload_offset: int):
    header = await zip_reader.read_range(payload_offset, 24)
    if len(header) < 24 or not header.startswith(PAYLOAD_MAGIC):
        raise PayloadError("Invalid payload.bin header magic.")

    version, manifest_len, metadata_sig_len = struct.unpack(">QQI", header[4:24])
    if version != 2:
        raise PayloadError(f"Unsupported payload version: {version}")
    if manifest_len <= 0 or manifest_len > MAX_MANIFEST_BYTES:
        raise PayloadError("Payload manifest exceeds the 16 MiB safety limit.")
    if payload_offset + 24 + manifest_len + metadata_sig_len > zip_reader.size:
        raise PayloadError("Payload metadata points outside the firmware archive.")

    manifest_bytes = await zip_reader.read_range(payload_offset + 24, manifest_len)
    manifest = DeltaArchiveManifest()
    manifest.ParseFromString(manifest_bytes)

    data_base_offset = payload_offset + 24 + manifest_len + metadata_sig_len
    block_size = manifest.block_size or 4096
    return manifest, block_size, data_base_offset


async def extract_partition_image(
    zip_reader,
    manifest,
    block_size: int,
    data_base_offset: int,
    partition_name: str,
    output_path: Path,
    progress_callback=None,
) -> Path:
    target = None
    for part in manifest.partitions:
        if part.partition_name == partition_name:
            target = part
            break

    if target is None:
        raise PayloadError(f"Partition '{partition_name}' was not found in payload.bin.")

    total_size = target.new_partition_info.size
    if total_size < 0 or total_size > MAX_PARTITION_BYTES:
        raise PayloadError("Partition exceeds the 8 GiB per-image safety limit.")
    if len(target.operations) > MAX_OPERATIONS_PER_PARTITION:
        raise PayloadError("Partition contains too many payload operations.")
    dctx = zstd.ZstdDecompressor()
    image_hash = hashlib.sha256()

    with open(output_path, "wb") as out_file:
        if total_size > 0:
            out_file.truncate(total_size)

        operation_total = max(1, len(target.operations))
        for operation_index, op in enumerate(target.operations, start=1):
            if op.type in (6, 7):
                if progress_callback:
                    progress_callback(operation_index, operation_total)
                continue

            if op.type not in (0, 1, 8, 14):
                raise PayloadError(
                    "Incremental OTA patch operations are not supported. Please provide a Full OTA firmware ZIP."
                )

            if op.data_length < 0 or op.data_length > MAX_OPERATION_BYTES:
                raise PayloadError("Payload operation exceeds the 256 MiB safety limit.")
            if data_base_offset + op.data_offset + op.data_length > zip_reader.size:
                raise PayloadError("Payload operation points outside the firmware archive.")
            expected_extent_bytes = sum(ext.num_blocks * block_size for ext in op.dst_extents)
            if expected_extent_bytes > MAX_OPERATION_BYTES:
                raise PayloadError("Payload operation expands beyond the 256 MiB safety limit.")
            raw_chunk = await zip_reader.read_range(
                data_base_offset + op.data_offset, op.data_length
            )

            if op.data_sha256_hash:
                digest = hashlib.sha256(raw_chunk).digest()
                if digest != op.data_sha256_hash:
                    raise PayloadError("Block SHA-256 verification failed during extraction.")

            if op.type == 0:
                decompressed = raw_chunk
            elif op.type == 1:
                decompressed = bz2.decompress(raw_chunk)
            elif op.type == 8:
                decompressed = lzma.decompress(raw_chunk)
            elif op.type == 14:
                decompressed = dctx.decompress(raw_chunk, max_output_size=MAX_OPERATION_BYTES)

            if len(decompressed) > MAX_OPERATION_BYTES or len(decompressed) < expected_extent_bytes:
                raise PayloadError("Decompressed payload operation has an invalid output size.")

            cursor = 0
            for ext in op.dst_extents:
                write_len = ext.num_blocks * block_size
                byte_offset = ext.start_block * block_size
                if byte_offset < 0 or byte_offset + write_len > total_size:
                    raise PayloadError("Payload destination extent exceeds the partition image size.")
                out_file.seek(byte_offset)
                out_file.write(decompressed[cursor : cursor + write_len])
                cursor += write_len
            if progress_callback:
                progress_callback(operation_index, operation_total)

        out_file.flush()

    expected_hash = target.new_partition_info.hash
    if expected_hash:
        with open(output_path, "rb") as image_file:
            for chunk in iter(lambda: image_file.read(1024 * 1024), b""):
                image_hash.update(chunk)
        if image_hash.digest() != expected_hash:
            output_path.unlink(missing_ok=True)
            raise PayloadError("Extracted image SHA-256 does not match the partition manifest.")

    return output_path
  
