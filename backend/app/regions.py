"""Pilot flood regions for India. bbox = [west, south, east, north].
Dates are starting points - verify against news / ISRO Bhuvan before final use."""

REGIONS = {
    "assam_brahmaputra": {
        "name": "Assam - Brahmaputra (Majuli)",
        "bbox": [93.6, 26.8, 94.6, 27.3],
        "before": ["2020-05-01", "2020-05-30"],
        "after": ["2020-07-10", "2020-07-20"],
    },
    "bihar_kosi": {
        "name": "Bihar - Kosi basin",
        "bbox": [86.4, 25.8, 87.2, 26.5],
        "before": ["2020-05-01", "2020-05-30"],
        "after": ["2020-08-01", "2020-08-15"],
    },
    "kerala_kuttanad": {
        "name": "Kerala - Kuttanad (2018 floods)",
        "bbox": [76.2, 9.3, 76.6, 9.8],
        "before": ["2018-07-01", "2018-07-20"],
        "after": ["2018-08-15", "2018-08-30"],
    },
    "chennai": {
        "name": "Chennai (Cyclone Michaung, 2023)",
        "bbox": [80.0, 12.8, 80.4, 13.3],
        "before": ["2023-11-15", "2023-11-30"],
        "after": ["2023-12-05", "2023-12-10"],
    },
    "odisha_mahanadi": {
        "name": "Odisha - Mahanadi delta",
        "bbox": [85.6, 20.2, 86.2, 20.7],
        "before": ["2022-08-01", "2022-08-20"],
        "after": ["2022-09-08", "2022-09-20"],
    },
}
