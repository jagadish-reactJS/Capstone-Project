import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Device
from app.schemas.evidence_schema import DeviceEvidence

logger = logging.getLogger(__name__)


class DeviceToolError(RuntimeError):
    pass


def device_to_schema(device: Device) -> DeviceEvidence:
    return DeviceEvidence(
        device_id=device.id,
        device_fingerprint=device.device_fingerprint,
        customer_id=device.customer_id,
        label=device.label,
        platform=device.platform,
        ip_address=device.ip_address,
        user_agent=device.user_agent,
        is_recognized=device.is_recognized,
        first_seen_at=device.first_seen_at,
        last_seen_at=device.last_seen_at,
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


class DeviceEvidenceTool:
    """Approved read-only device evidence access."""

    name = "device_tool"

    def get_device_by_id(self, session: Session, device_id: int) -> DeviceEvidence | None:
        """Read one device by database ID. This method performs no write or commit."""
        if device_id <= 0:
            raise ValueError("device_id must be a positive integer")
        device = session.scalar(select(Device).where(Device.id == device_id))
        if device is None:
            logger.info("Device evidence not found", extra={"device_id": device_id})
            return None
        return device_to_schema(device)

    def get_device_by_fingerprint(
        self,
        session: Session,
        device_fingerprint: str,
    ) -> DeviceEvidence | None:
        """Read one device by fingerprint. This method performs no write or commit."""
        if not device_fingerprint or not device_fingerprint.strip():
            raise ValueError("device_fingerprint cannot be blank")
        device = session.scalar(
            select(Device).where(Device.device_fingerprint == device_fingerprint.strip())
        )
        if device is None:
            logger.info(
                "Device evidence not found by fingerprint",
                extra={"fingerprint_present": True},
            )
            return None
        return device_to_schema(device)
