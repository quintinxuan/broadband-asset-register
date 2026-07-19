from app.models.broadband import Broadband
from app.services.broadbands import broadband_list_row


def test_broadband_list_row_masks_password() -> None:
    row = broadband_list_row(Broadband(asset_code="BB-001", carrier="电信", encrypted_password="ciphertext"))

    assert row == {"asset_code": "BB-001", "carrier": "电信", "password": "••••••••"}
