import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import boto3
from botocore.config import Config


@dataclass
class Storage:
    bucket: str
    client: Any

    @classmethod
    def create(
        cls, *, bucket: str, endpoint: str | None, access_key: str, secret_key: str, region: str
    ) -> Storage:
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        return cls(bucket, client)

    async def get(self, key: str) -> bytes:
        def _get() -> bytes:
            body: bytes = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
            return body

        return await asyncio.to_thread(_get)

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )

    async def delete(self, keys: list[str]) -> int:
        def _delete() -> int:
            for start in range(0, len(keys), 1000):
                chunk = [{"Key": k} for k in keys[start : start + 1000]]
                self.client.delete_objects(
                    Bucket=self.bucket, Delete={"Objects": chunk, "Quiet": True}
                )
            return len(keys)

        return await asyncio.to_thread(_delete) if keys else 0

    def _objects(self, prefix: str) -> Iterator[dict[str, Any]]:
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            yield from page.get("Contents", [])

    async def older_than(self, prefix: str, cutoff: datetime, suffix: str = "") -> list[str]:
        def _list() -> list[str]:
            return [
                o["Key"]
                for o in self._objects(prefix)
                if o["LastModified"] < cutoff and o["Key"].endswith(suffix)
            ]

        return await asyncio.to_thread(_list)

    async def abort_stale_uploads(self, prefix: str, cutoff: datetime) -> int:
        def _abort() -> int:
            aborted = 0
            paginator = self.client.get_paginator("list_multipart_uploads")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for upload in page.get("Uploads", []):
                    if upload["Initiated"] < cutoff:
                        self.client.abort_multipart_upload(
                            Bucket=self.bucket, Key=upload["Key"], UploadId=upload["UploadId"]
                        )
                        aborted += 1
            return aborted

        return await asyncio.to_thread(_abort)
