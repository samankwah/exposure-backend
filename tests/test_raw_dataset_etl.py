import unittest
from pathlib import Path

from scripts.build_raw_dataset import No2File, coverage_metadata, parse_no2_monthly_filename


class RawDatasetEtlTests(unittest.TestCase):
    def test_parse_haq_monthly_filename_extracts_year_and_month(self):
        year, month = parse_no2_monthly_filename("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022026.nc4")

        self.assertEqual(year, 2026)
        self.assertEqual(month, 2)

    def test_coverage_metadata_marks_partial_2026(self):
        files = [
            No2File(Path(f"HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_{month:02d}{year}.nc4"), year, month)
            for year in range(2019, 2026)
            for month in range(1, 13)
        ]
        files.extend(
            [
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_012026.nc4"), 2026, 1),
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022026.nc4"), 2026, 2),
            ]
        )

        metadata = coverage_metadata(files)

        self.assertEqual(metadata["years_covered"], [2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026])
        self.assertEqual(metadata["partial_years"], {"2026": {"months": [1, 2], "expected_months": 12, "observed_months": 2}})


if __name__ == "__main__":
    unittest.main()
