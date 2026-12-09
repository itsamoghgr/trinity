"""Business rules for SSH public keys: checking a key is real, its fingerprint, and handing keys to other modules.

Other modules call this service. They never use this module's repository or models directly.
This module depends on no other module's service.
"""

import base64
import binascii
import hashlib
import struct
import uuid

from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.modules.ssh_keys.models import SshKey
from app.modules.ssh_keys.repository import SshKeyRepository
from app.modules.ssh_keys.schemas import SshKeyCreateRequest, SshKeyResponse

MAXIMUM_KEYS_PER_USER = 20
MINIMUM_RSA_KEY_SIZE_IN_BITS = 2048
SUPPORTED_KEY_TYPES = {
    "ssh-ed25519",
    "ssh-rsa",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
    "sk-ssh-ed25519@openssh.com",
    "sk-ecdsa-sha2-nistp256@openssh.com",
}


class SshKeyService:
    def __init__(self, ssh_key_repository: SshKeyRepository) -> None:
        self.ssh_key_repository = ssh_key_repository

    async def list_my_keys(self, user_id: uuid.UUID) -> list[SshKeyResponse]:
        ssh_keys = await self.ssh_key_repository.list_keys_of_user(user_id)
        return [SshKeyResponse.model_validate(ssh_key) for ssh_key in ssh_keys]

    async def add_key(self, user_id: uuid.UUID, request: SshKeyCreateRequest) -> SshKeyResponse:
        if await self.ssh_key_repository.count_keys_of_user(user_id) >= MAXIMUM_KEYS_PER_USER:
            raise ConflictError(f"You can have at most {MAXIMUM_KEYS_PER_USER} keys. Delete one first.")

        key_type, key_data, comment = self._split_public_key_line(request.public_key)
        key_bytes = self._decode_and_check_key(key_type, key_data)
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key_bytes).digest()).decode().rstrip("=")

        # Stored in the standard one-line form, without anything pasted around it.
        normalised_public_key = f"{key_type} {key_data}" + (f" {comment}" if comment else "")
        ssh_key = await self.ssh_key_repository.add_key(
            SshKey(
                user_id=user_id,
                name=request.name,
                public_key=normalised_public_key,
                fingerprint=fingerprint,
                key_type=key_type,
            )
        )
        return SshKeyResponse.model_validate(ssh_key)

    async def delete_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> None:
        ssh_key = await self.ssh_key_repository.get_key_of_user(user_id, key_id)
        if ssh_key is None:
            raise NotFoundError("SSH key not found.")
        await self.ssh_key_repository.delete_key(ssh_key)

    async def list_keys_by_ids(self, key_ids: list[uuid.UUID]) -> list[SshKeyResponse]:
        """The keys with these ids that still exist, oldest first."""
        ssh_keys = await self.ssh_key_repository.list_keys_by_ids(key_ids)
        return [SshKeyResponse.model_validate(ssh_key) for ssh_key in ssh_keys]

    async def get_public_keys_of_user(self, user_id: uuid.UUID) -> list[str]:
        """The lines to put in a new VM's authorized_keys file."""
        ssh_keys = await self.ssh_key_repository.list_keys_of_user(user_id)
        return [ssh_key.public_key for ssh_key in ssh_keys]

    @staticmethod
    def _split_public_key_line(public_key_line: str) -> tuple[str, str, str]:
        if "PRIVATE KEY" in public_key_line:
            raise InvalidRequestError(
                "This is a private key. Never share it. Paste the public key instead (the .pub file)."
            )
        parts = public_key_line.split(maxsplit=2)
        if len(parts) < 2:
            raise InvalidRequestError(
                "This does not look like an SSH public key. It should start with ssh-ed25519, ssh-rsa or ecdsa-."
            )
        key_type, key_data = parts[0], parts[1]
        comment = parts[2] if len(parts) == 3 else ""
        if key_type not in SUPPORTED_KEY_TYPES:
            raise InvalidRequestError(
                f"Unsupported key type '{key_type}'. Supported: " + ", ".join(sorted(SUPPORTED_KEY_TYPES))
            )
        return key_type, key_data, comment

    @staticmethod
    def _decode_and_check_key(key_type: str, key_data: str) -> bytes:
        try:
            key_bytes = base64.b64decode(key_data, validate=True)
        except (binascii.Error, ValueError) as error:
            raise InvalidRequestError("The key is damaged: it is not valid base64.") from error

        fields = SshKeyService._read_length_prefixed_fields(key_bytes)
        # The key's own data repeats its type; a mismatch means a damaged or edited key.
        if not fields or fields[0] != key_type.encode():
            raise InvalidRequestError("The key is damaged: its type does not match its contents.")

        if key_type == "ssh-rsa":
            # ssh-rsa data: type, public exponent, modulus. The modulus length is the key size.
            if len(fields) < 3:
                raise InvalidRequestError("The key is damaged.")
            modulus_size_in_bits = int.from_bytes(fields[2], "big").bit_length()
            if modulus_size_in_bits < MINIMUM_RSA_KEY_SIZE_IN_BITS:
                raise InvalidRequestError(
                    f"RSA keys must be at least {MINIMUM_RSA_KEY_SIZE_IN_BITS} bits; this one is "
                    f"{modulus_size_in_bits}. Create a new key with: ssh-keygen -t ed25519"
                )
        return key_bytes

    @staticmethod
    def _read_length_prefixed_fields(key_bytes: bytes) -> list[bytes]:
        """SSH key data is a series of fields, each preceded by its 4-byte length."""
        fields: list[bytes] = []
        position = 0
        while position < len(key_bytes):
            if position + 4 > len(key_bytes):
                raise InvalidRequestError("The key is damaged: it ends early.")
            (field_length,) = struct.unpack(">I", key_bytes[position : position + 4])
            position += 4
            if position + field_length > len(key_bytes):
                raise InvalidRequestError("The key is damaged: it ends early.")
            fields.append(key_bytes[position : position + field_length])
            position += field_length
        return fields
