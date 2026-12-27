"""E-readers"""
import pytest

from app import devices


def value(args, name):
    return args[args.index(name) + 1]


def test_every_device_is_complete():
    identifiers = [device.identifier for device in devices.DEVICES]
    assert len(identifiers) == len(set(identifiers))
    for device in devices.DEVICES:
        assert device.brand in devices.BRANDS
        assert device.name or device.brand == devices.OTHER
        assert 0 < device.width < device.height
        # the announced diagonal matches the pixels
        diagonal = (device.width ** 2 + device.height ** 2) ** 0.5 / device.dpi
        assert diagonal == pytest.approx(device.inches, rel=0.03), device


@pytest.mark.parametrize("brand", devices.BRANDS)
def test_models_of_a_brand_have_different_names(brand):
    models = devices.models(brand)
    assert models
    assert len({(m.name, m.inches, m.has_color) for m in models}) == len(models)


def test_devices_known_by_k2pdfopt_use_its_settings():
    assert devices.options("kp3") == ["-dev", "kp3"]


def test_other_devices_describe_their_screen():
    # same area as the Oasis 2, which has the same screen: 1200 x 1583
    args = devices.options("kindle-paperwhite-2026")
    assert int(value(args, "-w")[:-1]) == pytest.approx(1200, abs=5)
    assert int(value(args, "-h")[:-1]) == pytest.approx(1583, abs=5)
    assert value(args, "-w").endswith("p") and value(args, "-h").endswith("p")
    assert value(args, "-dpi") == "300"


def test_color_is_kept_for_color_screens_only():
    assert "-c" in devices.options("kindle-colorsoft")
    assert "-c" in devices.options("other-7-color")
    assert "-c" not in devices.options("kindle-paperwhite-2026")


def test_unknown_device():
    assert devices.find("nothing") is None
    assert devices.find(None) is None


@pytest.mark.parametrize(
    "name", ["Paperwhite Signature", "Colorsoft Signature", "Kindle Aluminum"]
)
def test_variants_with_the_same_screen_can_be_found_by_name(name):
    assert any(name in device.name for device in devices.models("Kindle"))
