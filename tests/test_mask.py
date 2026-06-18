from app.utils.mask import mask_email, mask_secret


def test_mask_email():
    assert mask_email("alice@example.com").startswith("al***@")


def test_mask_secret():
    masked = mask_secret("sk-or-v1-abcdef1234567890")
    assert masked.startswith("sk-o")
    assert masked.endswith("7890")

