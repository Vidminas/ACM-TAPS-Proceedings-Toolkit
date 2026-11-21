"""Reading Excel workbooks from EasyChair, TAPS and committee spreadsheets."""

import pandas as pd


def open_workbook(path) -> pd.ExcelFile:
    """
    Open an Excel workbook for reading with pd.read_excel(workbook, sheet).

    Uses the calamine engine, not openpyxl (the pandas default for .xlsx).
    EasyChair writes colours with 10 hex digits (e.g. rgb="0000FF0000") in
    its stylesheet, and openpyxl rejects the whole workbook for that
    ("Colors must be aRGB hex values"). Calamine reads cell values only and
    ignores the stylesheet.
    """
    return pd.ExcelFile(path, engine="calamine")
