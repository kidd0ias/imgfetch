import struct
import httpx

EOCD_SIG = b"\x50\x4b\x05\x06"
ZIP64_EOCD_LOC_SIG = b"\x50\x4b\x06\x07"
ZIP64_EOCD_SIG = b"\x50\x4b\x06\x06"
CD_HEADER_SIG = b"\x50\x4b\x01\x02"
LOCAL_HEADER_SIG = b"\x50\x4b\x03\x04"


class RemoteRangeError(Exception):
    pass


class RemoteZipReader:
    def __init__(self, url: str, client: httpx.AsyncClient):
        self.url = url
        self.client = client
        self.size = 0
        self.entries: dict[str, dict] = {}

    async def read_range(self, start: int, length: int) -> bytes:
        end = start + length - 1
        headers = {"Range": f"bytes={start}-{end}"}
        resp = await self.client.get(self.url, headers=headers)
        if resp.status_code not in (206, 200):
            raise RemoteRangeError(f"Remote server returned HTTP {resp.status_code}")
        data = resp.content
        if resp.status_code == 200:
            return data[start : start + length]
        return data

    async def initialize(self) -> None:
        head = await self.client.head(self.url)
        if head.status_code >= 400:
            probe = await self.client.get(self.url, headers={"Range": "bytes=0-0"})
            if probe.status_code != 206:
                raise RemoteRangeError("URL is unreachable or does not support HTTP Range requests.")
            content_range = probe.headers.get("Content-Range", "")
            if "/" not in content_range:
                raise RemoteRangeError("Could not determine remote file size.")
            self.size = int(content_range.split("/")[-1])
        else:
            length_str = head.headers.get("Content-Length")
            if not length_str:
                probe = await self.client.get(self.url, headers={"Range": "bytes=0-0"})
                content_range = probe.headers.get("Content-Range", "")
                if "/" not in content_range:
                    raise RemoteRangeError("Remote server did not expose archive size.")
                self.size = int(content_range.split("/")[-1])
            else:
                self.size = int(length_str)

        if self.size < 22:
            raise RemoteRangeError("File is too small to be a valid ZIP archive.")

        tail_len = min(65557, self.size)
        tail_start = self.size - tail_len
        tail = await self.read_range(tail_start, tail_len)

        eocd_pos = tail.rfind(EOCD_SIG)
        if eocd_pos == -1:
            raise RemoteRangeError("ZIP End of Central Directory not found. Ensure the link points directly to a .zip file.")

        eocd = tail[eocd_pos : eocd_pos + 22]
        _, _, _, _, total_entries, cd_size, cd_offset, _ = struct.unpack("<4sHHHHIIH", eocd)

        if cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF or total_entries == 0xFFFF:
            loc_pos = tail.rfind(ZIP64_EOCD_LOC_SIG, 0, eocd_pos)
            if loc_pos == -1:
                raise RemoteRangeError("ZIP64 locator missing.")
            _, _, zip64_eocd_offset, _ = struct.unpack("<4sIQI", tail[loc_pos : loc_pos + 20])
            z64_hdr = await self.read_range(zip64_eocd_offset, 56)
            if not z64_hdr.startswith(ZIP64_EOCD_SIG):
                raise RemoteRangeError("Invalid ZIP64 header.")
            _, _, _, _, _, _, _, total_entries, cd_size, cd_offset = struct.unpack("<4sQHHIIQQQQ", z64_hdr)

        cd_data = await self.read_range(cd_offset, cd_size)
        self._parse_central_directory(cd_data)

    def _parse_central_directory(self, cd_data: bytes) -> None:
        pos = 0
        limit = len(cd_data)
        while pos + 46 <= limit:
            sig = cd_data[pos : pos + 4]
            if sig != CD_HEADER_SIG:
                break
            (
                _,
                _,
                _,
                _,
                comp_method,
                _,
                _,
                _,
                comp_size,
                uncomp_size,
                name_len,
                extra_len,
                comment_len,
                _,
                _,
                _,
                local_offset,
            ) = struct.unpack("<4sHHHHHHIIIHHHHHII", cd_data[pos : pos + 46])

            name_bytes = cd_data[pos + 46 : pos + 46 + name_len]
            filename = name_bytes.decode("utf-8", errors="replace")
            extra = cd_data[pos + 46 + name_len : pos + 46 + name_len + extra_len]

            if comp_size == 0xFFFFFFFF or uncomp_size == 0xFFFFFFFF or local_offset == 0xFFFFFFFF:
                epos = 0
                while epos + 4 <= len(extra):
                    eid, esize = struct.unpack("<HH", extra[epos : epos + 4])
                    if eid == 0x0001:
                        zdata = extra[epos + 4 : epos + 4 + esize]
                        zidx = 0
                        if uncomp_size == 0xFFFFFFFF and zidx + 8 <= len(zdata):
                            uncomp_size = struct.unpack("<Q", zdata[zidx : zidx + 8])[0]
                            zidx += 8
                        if comp_size == 0xFFFFFFFF and zidx + 8 <= len(zdata):
                            comp_size = struct.unpack("<Q", zdata[zidx : zidx + 8])[0]
                            zidx += 8
                        if local_offset == 0xFFFFFFFF and zidx + 8 <= len(zdata):
                            local_offset = struct.unpack("<Q", zdata[zidx : zidx + 8])[0]
                        break
                    epos += 4 + esize

            self.entries[filename] = {
                "filename": filename,
                "comp_method": comp_method,
                "comp_size": comp_size,
                "uncomp_size": uncomp_size,
                "local_offset": local_offset,
            }
            pos += 46 + name_len + extra_len + comment_len

    async def get_data_offset(self, entry: dict) -> int:
        local_hdr = await self.read_range(entry["local_offset"], 30)
        if not local_hdr.startswith(LOCAL_HEADER_SIG):
            raise RemoteRangeError("Invalid ZIP local file header.")
        name_len, extra_len = struct.unpack("<HH", local_hdr[26:30])
        return entry["local_offset"] + 30 + name_len + extra_len
      
