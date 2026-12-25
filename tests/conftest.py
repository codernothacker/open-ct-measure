"""A made-up CT study: a box-shaped body with known HU, written as real DICOM files."""

import numpy as np
import pydicom
import pytest
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid


@pytest.fixture
def make_series():
    def make(folder, study="1.2.3", slices=40, step=4.0, hu=None, orientation=(1, 0, 0, 0, 1, 0),
             skip=(), **tags):  # fmt: skip
        """Slice k lies at z = k * step. Slope 2 and intercept -1000 catch a missing rescale."""
        folder.mkdir(parents=True, exist_ok=True)
        if hu is None:
            hu = np.full((slices, 32, 48), -1000)
            hu[:, 8:24, 8:40] = 50
        uid = generate_uid()
        for k in range(slices):
            if k in skip:
                continue
            meta = FileMetaDataset()
            meta.MediaStorageSOPClassUID = CTImageStorage
            meta.MediaStorageSOPInstanceUID = generate_uid()
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
            # File names run against the slice order on purpose.
            path = folder / f"{uid[-6:]}_{slices - k:04d}.dcm"
            ds = FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
            ds.SOPClassUID, ds.SOPInstanceUID = CTImageStorage, meta.MediaStorageSOPInstanceUID
            ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.Modality = study, uid, "CT"
            ds.PatientName, ds.PatientID, ds.PatientAge = "Test^Phantom", "P1", "050Y"
            ds.PatientBirthDate, ds.PatientSex = "19700101", "O"
            ds.StudyDate, ds.StudyTime, ds.StudyID, ds.AccessionNumber = "20200101", "", "", ""
            ds.ImageType = ["ORIGINAL", "PRIMARY", "AXIAL"]
            ds.ImageOrientationPatient = list(orientation)
            ds.ImagePositionPatient = [0, 0, k * step]
            ds.InstanceNumber = k + 1
            ds.PixelSpacing, ds.SliceThickness = [0.8, 0.5], step
            ds.ConvolutionKernel = "STANDARD"
            ds.Rows, ds.Columns = hu.shape[1:]
            ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
            ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 1
            ds.RescaleSlope, ds.RescaleIntercept = 2, -1000
            for name, value in tags.items():
                setattr(ds, name, value)
            ds.PixelData = ((hu[k] + 1000) // 2).astype(np.int16).tobytes()
            ds.save_as(path, enforce_file_format=True)
        return uid

    return make


@pytest.fixture
def first_image():
    def find(folder):
        return pydicom.dcmread(sorted(folder.rglob("*.dcm"))[0])

    return find
