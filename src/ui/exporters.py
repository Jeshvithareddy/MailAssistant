"""CSV export helpers with spreadsheet formula-injection protection."""
import pandas as pd


def neutralize_cell(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return value
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def dataframe_csv(frame: pd.DataFrame) -> bytes:
    safe = frame.copy()
    for column in safe.columns:
        safe[column] = safe[column].map(neutralize_cell)
    return safe.to_csv(index=False).encode("utf-8-sig")
