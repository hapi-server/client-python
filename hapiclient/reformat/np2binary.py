def np2binary(data):
  """Serialize structured NumPy records in HAPI binary wire format.

  Parameters
  ----------
  data : numpy.ndarray
      Structured array whose dtype is used to determine HAPI binary wire
      layout, including field order, offsets, widths, and byte order.

  Returns
  -------
  bytes
      Raw record bytes, without dtype validation or conversion.
  """
  return data.tobytes()
