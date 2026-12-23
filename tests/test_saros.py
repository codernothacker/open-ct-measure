import numpy as np
import pydicom
import pytest
import SimpleITK as sitk

from ctmeasure.io.saros import check_same_grid, largest_gap_ratio, resample_like_saros


def volume(size=(8, 6, 50), spacing=(0.8, 0.8, 1.0), origin=(1.0, 2.0, 3.0)):
    z = np.arange(size[2], dtype=np.float32)[:, None, None]
    image = sitk.GetImageFromArray(np.broadcast_to(z, size[::-1]).copy())
    image.SetSpacing(spacing)
    image.SetOrigin(origin)
    return image


def test_resampling_keeps_slice_positions():
    out = resample_like_saros(volume())
    assert out.GetSize() == (8, 6, 10)
    assert out.GetSpacing() == (0.8, 0.8, 5.0)
    # Voxel value equals the source slice number, so slice k must read 5k.
    assert sitk.GetArrayFromImage(out)[:, 0, 0] == pytest.approx(np.arange(10) * 5)


def test_same_grid_passes():
    check_same_grid(volume(), volume(), "case")


@pytest.mark.parametrize(
    "other",
    [
        volume(size=(8, 6, 49)),
        volume(origin=(1.0, 2.0, 8.0)),
        volume(spacing=(0.8, 0.8, 1.1)),
        sitk.Flip(volume(), (False, False, True)),
    ],
    ids=["size", "origin", "spacing", "flipped"],
)
def test_different_grid_is_rejected(other):
    with pytest.raises(ValueError):
        check_same_grid(volume(), other, "case")


def write_series(folder, positions):
    for number, z in enumerate(positions):
        header = pydicom.Dataset()
        header.SOPClassUID = pydicom.uid.CTImageStorage
        header.SOPInstanceUID = pydicom.uid.generate_uid()
        header.ImagePositionPatient = [0, 0, z]
        header.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        header.file_meta = pydicom.dataset.FileMetaDataset()
        header.file_meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian
        header.save_as(folder / f"{number}.dcm", enforce_file_format=True)


def test_missing_slice_shows_as_a_large_gap(tmp_path):
    write_series(tmp_path, [0, 2, 4, 6, 8])
    assert largest_gap_ratio(tmp_path) == pytest.approx(1)
    (tmp_path / "2.dcm").unlink()
    assert largest_gap_ratio(tmp_path) == pytest.approx(2)
