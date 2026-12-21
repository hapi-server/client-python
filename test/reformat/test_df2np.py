from hapiclient.reformat.df2np import _df_infer_meta, df2np


def test_df2np_primary_time():
  """Preserve valid HAPI strings and serialize datetime columns without truncating Z."""
  import pandas as pd

  expected = b'2020-01-01T10:00:00.123Z'
  for times in (
    pd.Series([expected.decode()], dtype='string'),
    pd.to_datetime(['2020-01-01T10:00:00.123456']),
    pd.to_datetime(['2020-01-01T12:00:00.123456+02:00']),
  ):
    df = pd.DataFrame({'Time': times})
    original = df.copy()
    assert df2np(df)['Time'][0] == expected
    pd.testing.assert_frame_equal(df, original)


def test_df2np():
  """Check DataFrame conversion and metadata validation."""
  import copy

  import numpy as np
  import pandas as pd

  def assert_meta_error(meta, message):
    """Check that invalid metadata raises ValueError with the expected text."""
    try:
      df2np(df.copy(), meta)
    except ValueError as exc:
      assert message in str(exc), f"Expected {message!r}, got {str(exc)!r}"
    else:
      raise AssertionError(f"Expected ValueError containing: {message}")

  # Create a sample DataFrame with time index and numeric columns
  time_index = pd.date_range(start='2023-01-01', periods=5, freq='D')
  df = pd.DataFrame({
      'time': time_index,
      'col1': np.arange(5),
      'col2': np.random.rand(5),
      'col3': ['a', 'bb', 'ccc', 'dddd', 'eeeee'],
      ('vector', (0, )): np.random.rand(5),
      ('vector', (1, )): np.random.rand(5)
  })

  meta = _df_infer_meta(df)

  meta_fewer_parameters = copy.deepcopy(meta)
  meta_fewer_parameters['parameters'].pop()
  assert_meta_error(
    meta_fewer_parameters,
    "Number of parameters in meta (4) does not match inferred meta (5)",
  )

  parameter_indices = {
    parameter['name']: index
    for index, parameter in enumerate(meta['parameters'])
  }

  meta_different_name = copy.deepcopy(meta)
  meta_different_name['parameters'][parameter_indices['col1']]['name'] = 'renamed'
  assert_meta_error(
    meta_different_name,
    "Parameter names in meta (['time', 'renamed', 'col2', 'col3', 'vector']) "
    "do not match inferred meta (['time', 'col1', 'col2', 'col3', 'vector'])",
  )

  meta_different_order = copy.deepcopy(meta)
  meta_different_order['parameters'][1:3] = reversed(meta_different_order['parameters'][1:3])
  assert_meta_error(
    meta_different_order,
    "Parameter order in meta (['time', 'col2', 'col1', 'col3', 'vector']) "
    "does not match inferred meta (['time', 'col1', 'col2', 'col3', 'vector'])",
  )

  for parameter_name, key in [
    ('col1', 'type'),
    ('col3', 'length'),
    ('vector', 'size'),
  ]:
    meta_missing_key = copy.deepcopy(meta)
    del meta_missing_key['parameters'][parameter_indices[parameter_name]][key]
    assert_meta_error(
      meta_missing_key,
      f"Parameter '{key}' missing in given meta for {parameter_name}",
    )

  for key, value in [('length', 1), ('size', [2])]:
    meta_extra_key = copy.deepcopy(meta)
    meta_extra_key['parameters'][parameter_indices['col1']][key] = value
    assert_meta_error(
      meta_extra_key,
      f"Parameter '{key}' in given meta not in inferred meta for col1",
    )

  meta_scalar_size = copy.deepcopy(meta)
  meta_scalar_size['parameters'][parameter_indices['col1']]['size'] = [1]
  df2np(df.copy(), meta_scalar_size)

  for parameter_name, key, value in [
    ('col1', 'type', 'double'),
    ('col3', 'length', meta['parameters'][parameter_indices['col3']]['length'] - 1),
    ('vector', 'size', [3]),
  ]:
    meta_mismatch = copy.deepcopy(meta)
    meta_mismatch['parameters'][parameter_indices[parameter_name]][key] = value
    assert_meta_error(meta_mismatch, f"Parameter '{key}' mismatch")

  meta_padded_string = copy.deepcopy(meta)
  meta_padded_string['parameters'][parameter_indices['col3']]['length'] += 3
  df2np(df.copy(), meta_padded_string)

  meta_with_units = copy.deepcopy(meta)
  meta_with_units['parameters'][parameter_indices['col1']]['units'] = 'count'
  df2np(df.copy(), meta_with_units)

  data_np = df2np(df, meta)
