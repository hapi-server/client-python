
def np2csv(data, meta):
  """Convert the output of hapi() to HAPI CSV wire format string.

  Parameters
  ----------
  data : numpy.ndarray
      Structured array returned by hapiclient.hapi().
  meta : dict
      HAPI metadata returned alongside the array.

  Returns
  -------
  str
      CSV text with a header row and no row index. Array components are
      written as separate columns in row-major order. Primary timestamps
      retain their original format, and fixed-width byte strings are
      decoded as UTF-8.
  """
  from hapiclient.reformat.np2df import np2df

  df = np2df(data, meta, time_format=None)
  for column in df.columns:
    name = column[0] if isinstance(column, tuple) else column
    if data[name].dtype.kind == 'S':
      # Decode byte strings to UTF-8 text for CSV output.
      df[column] = df[column].str.decode('utf-8')
  return df.to_csv(index=False)
