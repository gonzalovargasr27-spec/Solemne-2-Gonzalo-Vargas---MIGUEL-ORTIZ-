import pandas as pd
from typing import Dict, Optional, Tuple

def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Normaliza strings comunes a NA
    df.replace(["", "NA", "N/A", "null", "None", None], pd.NA, inplace=True)
    return df

def infer_datetime_column(df: pd.DataFrame) -> Optional[str]:
    """
    Intenta adivinar una columna de fecha por nombre.
    """
    candidates = [c for c in df.columns if isinstance(c, str)]
    name_hits = [c for c in candidates if c.strip().lower() in ("fecha", "date", "periodo", "period", "timestamp")]
    if name_hits:
        return name_hits[0]
    # heurística: contiene 'fecha'
    contains = [c for c in candidates if "fecha" in c.lower()]
    return contains[0] if contains else None

def add_datetime(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
    return df

def kpis(df: pd.DataFrame) -> Dict[str, int]:
    return {
        "filas": int(df.shape[0]),
        "columnas": int(df.shape[1]),
        "nulos": int(df.isna().sum().sum()),
    }

def numeric_summary(df: pd.DataFrame) -> pd.DataFrame:
    num = df.select_dtypes(include="number")
    if num.empty:
        return pd.DataFrame()
    return num.describe().T

def top_counts(df: pd.DataFrame, col: str, n: int = 15) -> pd.Series:
    s = df[col].dropna()
    return s.value_counts().head(n)

def time_aggregate(df: pd.DataFrame, date_col: str, freq: str = "M") -> pd.Series:
    """
    Cuenta registros por periodo (M=mensual, W=semanal, D=diario).
    """
    s = df.dropna(subset=[date_col]).copy()
    s = s.set_index(date_col).sort_index()
    return s.resample(freq).size()
