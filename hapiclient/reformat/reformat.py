"""Convert HAPI records between NumPy, pandas, and HAPI wire formats (CSV and binary)."""

from .np2df import np2df


def reformat(data, out_format, meta):
  """Convert HAPI NumPy array with named fields to binary, CSV, or a DataFrame.

  Binary output assumes the structured dtype already matches the HAPI wire layout.
  CSV output uses one column per array component, in row-major order.
  """
  import numpy as np
  if not isinstance(data, np.ndarray):
    raise TypeError("data must be a NumPy ndarray")
  if not out_format in ('binary', 'csv', 'dataframe'):
    raise ValueError(f"Unsupported output format: {out_format}")

  if out_format == 'binary':
    return data.tobytes()
  elif out_format == 'csv':
    df = np2df(data, meta, time_format=None)
    for column in df.columns:
      name = column[0] if isinstance(column, tuple) else column
      if data[name].dtype.kind == 'S':
        df[column] = df[column].str.decode('utf-8')
    return df.to_csv(index=False)
  elif out_format == 'dataframe':
    return np2df(data, meta)
