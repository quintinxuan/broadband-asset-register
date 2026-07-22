from app.services.broadbands import BroadbandListRow


def test_broadband_list_row_masks_password() -> None:
    row = BroadbandListRow(id="broadband-id", asset_code="BB-001", carrier="电信", has_password=True)

    assert row.asset_code == "BB-001"
    assert row.carrier == "电信"
    assert row.has_password is True
    assert not hasattr(row, "encrypted_password")
