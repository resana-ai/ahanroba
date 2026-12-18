import asyncio
from dataclasses import dataclass
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from ahanroba_common.errors import Problem


@dataclass
class Storage:
    bucket: str
    client: Any
    public_client: Any

    @classmethod
    def create(
        cls,
        *,
        bucket: str,
        endpoint: str | None,
        public_endpoint: str | None,
        access_key: str,
        secret_key: str,
        region: str,
    ) -> Storage:
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=cfg,
        )
        if not public_endpoint:
            return cls(bucket, client, None)
        public = boto3.client(
            "s3",
            endpoint_url=public_endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=cfg,
        )
        return cls(bucket, client, public)

    async def ensure_bucket(self) -> None:
        def _ensure() -> None:
            try:
                self.client.head_bucket(Bucket=self.bucket)
            except ClientError:
                self.client.create_bucket(Bucket=self.bucket)

        await asyncio.to_thread(_ensure)

    def require_public(self) -> None:
        if self.public_client is None:
            raise Problem(503, "browser-files-unavailable")

    def presign_put(self, key: str, content_type: str | None, expires: int = 7200) -> str:
        self.require_public()
        params: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type
        url: str = self.public_client.generate_presigned_url(
            "put_object", Params=params, ExpiresIn=expires
        )
        return url

    def presign_get(self, key: str, expires: int = 86400, filename: str | None = None) -> str:
        self.require_public()
        params: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        url: str = self.public_client.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=expires
        )
        return url

    async def start_multipart(self, key: str, content_type: str | None) -> str:
        def _start() -> str:
            kwargs: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
            if content_type:
                kwargs["ContentType"] = content_type
            return str(self.client.create_multipart_upload(**kwargs)["UploadId"])

        return await asyncio.to_thread(_start)

    def presign_part(self, key: str, upload_id: str, part_number: int, expires: int = 7200) -> str:
        self.require_public()
        url: str = self.public_client.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": part_number,
            },
            ExpiresIn=expires,
        )
        return url

    async def uploaded_parts(self, key: str, upload_id: str) -> list[dict[str, Any]]:
        def _list() -> list[dict[str, Any]]:
            resp = self.client.list_parts(Bucket=self.bucket, Key=key, UploadId=upload_id)
            return [
                {"part_number": p["PartNumber"], "etag": p["ETag"], "size": p["Size"]}
                for p in resp.get("Parts", [])
            ]

        return await asyncio.to_thread(_list)

    async def complete_multipart(
        self, key: str, upload_id: str, parts: list[dict[str, Any]]
    ) -> None:
        def _complete() -> None:
            self.client.complete_multipart_upload(
                Bucket=self.bucket,
                Key=key,
                UploadId=upload_id,
                MultipartUpload={
                    "Parts": [
                        {"PartNumber": p["part_number"], "ETag": p["etag"]}
                        for p in sorted(parts, key=lambda p: p["part_number"])
                    ]
                },
            )

        await asyncio.to_thread(_complete)

    async def exists(self, key: str) -> bool:
        def _head() -> bool:
            try:
                self.client.head_object(Bucket=self.bucket, Key=key)
            except ClientError:
                return False
            return True

        return await asyncio.to_thread(_head)

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await asyncio.to_thread(
            self.client.put_object, Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
        )

    async def get(self, key: str) -> bytes:
        def _get() -> bytes:
            body: bytes = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
            return body

        return await asyncio.to_thread(_get)

    async def delete_prefix(self, prefix: str) -> int:
        def _delete() -> int:
            count = 0
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                if keys:
                    self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})
                    count += len(keys)
            return count

        return await asyncio.to_thread(_delete)
