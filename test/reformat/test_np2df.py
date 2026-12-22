from hapiclient.reformat.df2np import _df_infer_meta, df2np
from hapiclient.reformat.np2df import _df_col_names, np2df
from util.compare import _compare_np_arrays
from util.samples import _sample, _samples


def _df_parameter_names(df):
  """Return distinct parameter names in DataFrame column order."""
  return list(dict.fromkeys(col[0] if isinstance(col, tuple) else col for col in df.columns))


def _df_columns(df, parameter, include_time=True):
  """Return column labels for a parameter and optionally the primary time."""

  if parameter not in df.columns and not any(
    isinstance(col, tuple) and col[0] == parameter for col in df.columns
  ):
    raise KeyError(f"Parameter '{parameter}' not found in DataFrame columns.")

  time_column = df.columns[0]
  if isinstance(time_column, tuple):
    raise ValueError("First column of DataFrame must be the primary time parameter, which must be scalar.")

  subset_columns = []
  if include_time:
    subset_columns.append(time_column)
  if parameter in df.columns:
    subset_columns.append(parameter)
  else:
    subset_columns.extend(col for col in df.columns if isinstance(col, tuple) and col[0] == parameter)

  return subset_columns


def test_np2df_name_map():
  """Check that parameter renaming leaves the row index unchanged."""

  from pandas.testing import assert_index_equal

  data, meta = _sample()
  original = np2df(data, meta)
  time_name = meta['parameters'][0]['name']

  name_map = {param['name']: f"{param['name']}_new" for param in meta['parameters']}
  df = np2df(data, meta, name_map=name_map)
  assert df.columns[0] == name_map[time_name]
  assert_index_equal(df.index, original.index)
  df_names = _df_parameter_names(df)
  for name in df_names:
    assert name in name_map.values(), f"Expected {name} to be in name_map values {name_map.values()}"

  df = np2df(data, meta, name_map={'scalar': 'scalar_new'})
  data_names = data.dtype.names
  df_names = _df_parameter_names(df)
  diff = set(data_names) - set(df_names)

  assert len(diff) == 1 and 'scalar' in diff, f"Expected 'scalar' to be the only differing column name, got {diff}"
  assert len(df_names) == len(data_names), f"Expected {len(data_names)} columns, got {len(df_names)}"
  assert 'scalar_new' in df_names, "Expected 'scalar_new' to be in DataFrame column names"


def test_np2df_include_exclude():
  """Check parameter selection and invalid include or exclude arguments."""

  data, meta = _sample()

  df = np2df(data, meta, parameters_include=['Time', 'scalar'])
  assert len(df.columns) == 2, f"Expected 2 columns, got {len(df.columns)}"
  assert 'Time' in df.columns, "Expected 'Time' column in DataFrame"
  assert 'scalar' in df.columns, "Expected 'scalar' column in DataFrame"

  df = np2df(data, meta, parameters_exclude=['Time', 'scalar'])
  assert 'Time' not in df.columns, "Expected 'Time' column to be excluded from DataFrame"
  assert 'scalar' not in df.columns, "Expected 'scalar' column to be excluded from DataFrame"
  np_names = data.dtype.names
  df_names = _df_parameter_names(df)
  if len(df_names) != len(np_names) - 2:
    raise AssertionError(f"Expected {len(np_names) - 2} columns, got {len(df_names)}")

  try:
    df = np2df(data, meta, parameters_include=['scalar'], parameters_exclude=['Time', 'scalar'])
  except ValueError as e:
    assert "Parameter 'scalar' is in both parameters_include and parameters_exclude" in str(e), f"Unexpected error message: {e}"

  try:
    df = np2df(data, meta, parameters_include=['INVALID'])
  except ValueError as e:
    assert "Parameter 'INVALID' in parameters_include is not one of" in str(e), f"Unexpected error message: {e}"

  try:
    df = np2df(data, meta, parameters_exclude=['INVALID'])
  except ValueError as e:
    assert "Parameter 'INVALID' in parameters_exclude is not one of" in str(e), f"Unexpected error message: {e}"


def test_np2df_testdata(versions=None):
  """Convert all TestData responses to DataFrame and back to NumPy array."""

  def check_round_trip(data, meta):
    df = np2df(data, meta, time_format=None)
    _compare_np_arrays(data, df2np(df, meta))

  for (version, dataset), (data, meta) in _samples(versions=versions).items():
    print(f'Testing TestData{version}, {dataset}')
    check_round_trip(data, meta)

    for parameter in meta['parameters']:
      name = parameter['name']
      print(f'Testing TestData{version}, {dataset}, {name}')
      check_round_trip(*_sample(version=version, dataset=dataset, parameters=name))


def test_df_infer_meta():
  """Check metadata inference for scalar and array columns and invalid inputs."""
  import datetime

  import numpy as np
  import pandas as pd
  import pytest

  def assert_value_error(value, message):
    """Check that inference raises ValueError with the expected text."""
    try:
      _df_infer_meta(value)
    except ValueError as exc:
      assert message in str(exc)
    else:
      raise AssertionError(f"Expected ValueError containing: {message}")

  # Input validation
  with pytest.raises(TypeError, match="Input must be a pandas DataFrame"):
    _df_infer_meta([])
  assert_value_error(
    pd.DataFrame(),
    "Input DataFrame is empty"
  )

  # Empty and unsupported scalar values
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'empty': [None, None],
    }),
    "Cannot determine length because column 'empty' contains only null values."
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'empty_string': pd.Series([pd.NA, pd.NA], dtype='string'),
    }),
    "Cannot determine length because column 'empty_string' contains only null values.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'empty_text': ['', ''],
    }),
    "Cannot determine length because column 'empty_text' contains only empty strings.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'empty_bytes': [b'', b''],
    }),
    "Cannot determine length because column 'empty_bytes' contains only empty strings.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'empty_boolean': pd.Series([pd.NA, pd.NA], dtype='boolean'),
    }),
    "Boolean column 'empty_boolean' is not supported.",
  )

  # Column label and parameter grouping validation
  invalid_names = [
    1,
    ('name',),
    ('name', ()),
    (1, (0,)),
    ('name', 0),
    ('name', (-1,)),
    ('name', (0, 'a')),
    ('name', (True,)),
    ('name', (np.int64(0),)),
  ]
  for name in invalid_names:
    assert_value_error(
      pd.DataFrame([1], columns=[name]),
      f"Unsupported DataFrame column name: {name!r}"
    )

  assert_value_error(
    pd.DataFrame({
      'collision': [1.0, 2.0],
      ('collision', (0,)): [3.0, 4.0],
      ('collision', (1,)): [5.0, 6.0]
    }),
    "'collision' is the name of a scalar and set of indexed columns.",
  )
  assert_value_error(
    pd.DataFrame(
      [
        ['2023-01-01T00:00:00Z', 1.0, 2.0],
        ['2023-01-01T00:00:01Z', 3.0, 4.0],
      ],
      columns=pd.Index(['Time', 'duplicate_scalar', 'duplicate_scalar'], dtype=object),
    ),
      "Column name 'duplicate_scalar' appears more than once.",
  )
  assert_value_error(
    pd.DataFrame([1], columns=[('value', (0,))]),
    "Use scalar column name 'value' instead of ('value', (0,))."
  )

  # Scalar mixed-type and unsupported-value validation
  assert_value_error(
    pd.DataFrame({'mixed': ['text', 1]}),
    "Column 'mixed' has mixed object value types.",
  )
  assert_value_error(
    pd.DataFrame({'mixed_text_bytes': ['text', b'bytes']}),
    "Column 'mixed_text_bytes' has mixed object value types.",
  )
  with pytest.raises(TypeError, match="Unsupported values in column 'unsupported'"):
    _df_infer_meta(pd.DataFrame({'unsupported': [object()]}))
  assert_value_error(
    pd.DataFrame({'Time': ['2023-01-01T00:00:00Z'], 'flag': [True]}),
    "Boolean column 'flag' is not supported.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'nullable_flag': pd.Series([True, pd.NA], dtype='boolean'),
    }),
    "Boolean column 'nullable_flag' is not supported.",
  )
  with pytest.raises(TypeError, match="Unsupported values in column 'complex'"):
    _df_infer_meta(pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z'],
      'complex': np.array([1 + 2j], dtype=np.complex128),
    }))
  assert_value_error(
    pd.DataFrame({
      'Time': [
        '2023-01-01T00:00:00Z',
        '2023-01-01T00:00:01Z',
      ],
      'mixed_datetime': pd.Series([
        datetime.datetime(2023, 1, 1),
        'not a datetime',
      ], dtype=object),
    }),
    "Column 'mixed_datetime' has mixed object value types.",
  )
  # Primary time position and scalar requirements
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'mixed_datetime_representations': pd.Series([
        datetime.datetime(2023, 1, 1),
        np.datetime64('2023-01-02T00:00:00'),
      ], dtype=object),
    }),
    "Column 'mixed_datetime_representations' has mixed object value types.",
  )

  assert_value_error(
    pd.DataFrame({
      'value': [1.0, 2.0],
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    }),
    "The first DataFrame column must be of type that resolves to an isotime parameter.",
  )
  assert_value_error(
    pd.DataFrame({'value': [1.0, 2.0]}),
    "The first DataFrame column must be of type that resolves to an isotime parameter.",
  )
  assert_value_error(
    pd.DataFrame({'label': ['not a time', 'still not a time']}),
    "The first DataFrame column must be of type that resolves to an isotime parameter.",
  )
  with pytest.raises(TypeError, match="primary time parameter, which must be scalar"):
    _df_infer_meta(pd.DataFrame(
      [
        ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
        ['2023-01-01T00:00:02Z', '2023-01-01T00:00:03Z'],
      ],
      columns=pd.Index([('Time', (0,)), ('Time', (1,))], dtype=object),
    ))

  # Indexed component type and representation consistency
  assert_value_error(
    pd.DataFrame({
      ('mixed_dtype', (0,)): np.array([1.0, 2.0], dtype=np.float64),
      ('mixed_dtype', (1,)): np.array([3, 4], dtype=np.int32),
    }),
    "Parameter 'mixed_dtype' has columns with different dtypes.",
  )
  assert_value_error(
    pd.DataFrame({
      ('mixed_object', (0,)): pd.Series(['text', 'more'], dtype=object),
      ('mixed_object', (1,)): pd.Series([
        datetime.datetime(2023, 1, 1),
        datetime.datetime(2023, 1, 2),
      ], dtype=object),
    }),
    "Parameter 'mixed_object' has columns with different inferred types.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('mixed_datetime_components', (0,)): pd.Series([
        datetime.datetime(2023, 1, 1),
        datetime.datetime(2023, 1, 2),
      ], dtype=object),
      ('mixed_datetime_components', (1,)): pd.Series([
        np.datetime64('2023-01-03T00:00:00'),
        np.datetime64('2023-01-04T00:00:00'),
      ], dtype=object),
    }),
    "Parameter 'mixed_datetime_components' mixes datetime representations.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('mixed_datetime_text_components', (0,)): pd.Series([
        datetime.datetime(2023, 1, 1),
        datetime.datetime(2023, 1, 2),
      ], dtype=object),
      ('mixed_datetime_text_components', (1,)): pd.Series([
        '2023-01-03T00:00:00Z',
        '2023-01-04T00:00:00Z',
      ], dtype=object),
    }),
    "Parameter 'mixed_datetime_text_components' mixes datetime and string representations.",
  )

  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('mixed_strings', (0,)): pd.Series(['text', 'more'], dtype=object),
      ('mixed_strings', (1,)): [b'bytes', b'more'],
    }),
    "Parameter 'mixed_strings' mixes text and byte string components.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('mixed_time_strings', (0,)): pd.Series([
        '2023-01-02T00:00:00Z',
        '2023-01-02T00:00:01Z',
      ], dtype=object),
      ('mixed_time_strings', (1,)): pd.Series([
        b'2023-01-03T00:00:00Z',
        b'2023-01-03T00:00:01Z',
      ], dtype=object),
    }),
    "Parameter 'mixed_time_strings' mixes text and byte string components.",
  )

  # Integer bounds and unsigned integer inference
  int32 = np.iinfo(np.int32)
  df = pd.DataFrame({
        'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
        'bounds': np.array([int32.min, int32.max], dtype=np.int64),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'bounds', 'type': 'integer'},
    ]
  }
  assert_value_error(
    pd.DataFrame({'overflow': [int32.min - 1]}),
    "Integer column 'overflow' cannot be represented as int32",
  )
  assert_value_error(
    pd.DataFrame({'overflow': [int32.max + 1]}),
    "Integer column 'overflow' cannot be represented as int32",
  )

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'unsigned_bounds': np.array([0, int32.max], dtype=np.uint64),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'unsigned_bounds', 'type': 'integer'},
    ]
  }
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z'],
      'unsigned_overflow': np.array([int32.max + 1], dtype=np.uint64),
    }),
    "Integer column 'unsigned_overflow' cannot be represented as int32",
  )

  # Primary time formats, parsing, and missing values
  df = pd.DataFrame({
    'Time': [b'2023-01-01T00:00:00Z', np.bytes_('2023-01-01T00:00:01Z')]
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
    ]
  }

  df = pd.DataFrame({'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z']})
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
    ]
  }

  assert_value_error(
    pd.DataFrame({'Time': pd.Series([pd.NaT, pd.NaT], dtype='datetime64[ns]')}),
    "Primary time column cannot contain missing values.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': pd.Series([
        np.datetime64('NaT'),
        np.datetime64('2023-01-01T00:00:00'),
      ], dtype=object),
    }),
    "Primary time column cannot contain missing values.",
  )
  assert_value_error(
    pd.DataFrame({'Time': pd.to_datetime(['2023-01-01T00:00:00Z', pd.NaT])}),
    "Primary time column cannot contain missing values.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': pd.Series([
        datetime.datetime(2023, 1, 1),
        None,
      ], dtype=object),
    }),
    "Primary time column cannot contain missing values.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': pd.Series(['2023-01-01T00:00:00Z', pd.NA], dtype='string'),
    }),
    "Primary time column cannot contain missing values.",
  )

  assert_value_error(
    pd.DataFrame({'Time': ['2023-13-01T00:00:00Z']}),
    "Column 'Time' looks like HAPI time but cannot be parsed:",
  )
  assert_value_error(
    pd.DataFrame({'Time': ['2023-01-01T00:00:00', '2023-01-01T00:00:01']}),
    "HAPI Times must have trailing Z.",
  )

  df = pd.DataFrame({'Time': ['2023-001T00:00:00Z', '2023-002T00:00:01Z']})
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 18},
    ]
  }

  df = pd.DataFrame({
    'Time': pd.Series([
      datetime.datetime(2023, 1, 1),
      datetime.datetime(2023, 1, 2),
    ], dtype=object)
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 27},
    ]
  }

  df = pd.DataFrame({
    'Time': pd.Series([
      np.datetime64('2023-01-01T00:00:00'),
      np.datetime64('2023-01-02T00:00:00'),
    ], dtype=object)
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 27},
    ]
  }

  # Scalar type inference and nullable values
  df = pd.DataFrame({
    'Time': pd.Series(
      [
        datetime.datetime(2023, 1, 1),
        datetime.datetime(2023, 1, 2),
        datetime.datetime(2023, 1, 3),
      ],
      dtype=object
    ),
    'count': pd.Series([1, pd.NA, 2], dtype='Int64'),
    'value': pd.Series([1.5, pd.NA, 2.5], dtype='Float64'),
    'label': pd.Series(['short', pd.NA, 'longer'], dtype='string'),
    'bytes': [b'a', None, np.bytes_(b'bytes')],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 27},
      {'name': 'count', 'type': 'integer'},
      {'name': 'value', 'type': 'double'},
      {'name': 'label', 'type': 'string', 'length': 6},
      {'name': 'bytes', 'type': 'string', 'length': 5},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'secondary_datetime': pd.Series([
      datetime.datetime(2023, 1, 1), None,
    ], dtype=object),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'secondary_datetime', 'type': 'isotime', 'length': 27},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'all_nan': np.array([np.nan, np.nan], dtype=np.float64),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'all_nan', 'type': 'double'},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'all_null_integer': pd.Series([pd.NA, pd.NA], dtype='Int64'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'all_null_integer', 'type': 'integer'},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'all_null_float': pd.Series([pd.NA, pd.NA], dtype='Float64'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'all_null_float', 'type': 'double'},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'all_nat_datetime': pd.Series([pd.NaT, pd.NaT], dtype='datetime64[ns]'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'all_nat_datetime', 'type': 'isotime', 'length': 27},
    ]
  }

  # String, byte, UTF-8, and secondary isotime inference
  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'label': [b'a', np.bytes_(b'longer')],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'label', 'type': 'string', 'length': 6},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'event_time': ['2023-01-02T00:00:00Z', '2023-01-02T00:00:01Z'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'event_time', 'type': 'isotime', 'length': 20},
    ]
  }

  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z'],
      'invalid_event_time': ['2023-13-01T00:00:00Z'],
    }),
    "Column 'invalid_event_time' looks like HAPI time but cannot be parsed:",
  )

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'nullable_text_time': pd.Series(['2023-01-02T00:00:00Z', pd.NA], dtype='string'),
    'nullable_byte_time': [b'2023-01-03T00:00:00Z', None],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'nullable_text_time', 'type': 'isotime', 'length': 20},
      {'name': 'nullable_byte_time', 'type': 'isotime', 'length': 20},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'mixed_time_text': ['2023-01-01T00:00:00Z', 'ordinary text'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'mixed_time_text', 'type': 'string', 'length': 20},
    ]
  }

  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z'],
      'invalid_utf8': [b'\xff'],
    }),
    "Column 'invalid_utf8' contains invalid UTF-8 bytes:",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      'later_invalid_utf8': [b'valid', b'\xff'],
    }),
    "Column 'later_invalid_utf8' contains invalid UTF-8 bytes:",
  )

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'utf8_label': ['\u00e9', '\U0001F600'], # First has two bytes in UTF-8, second has four bytes in UTF-8
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'utf8_label', 'type': 'string', 'length': 4},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    'utf8_bytes': [b'\xc3\xa9', b'\xf0\x9f\x98\x80'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'utf8_bytes', 'type': 'string', 'length': 4},
    ]
  }

  # Successful indexed parameter inference
  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('labels', (0,)): ['a', 'bb'],
    ('labels', (1,)): ['longer', 'wide'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'labels', 'type': 'string', 'length': 6, 'size': [2]},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('nullable_labels', (0,)): pd.Series(['a', pd.NA], dtype='string'),
    ('nullable_labels', (1,)): pd.Series(['longer', 'bb'], dtype='string'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'nullable_labels', 'type': 'string', 'length': 6, 'size': [2]},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('labels_with_empty_component', (0,)): pd.Series([pd.NA, pd.NA], dtype='string'),
    ('labels_with_empty_component', (1,)): pd.Series(['longer', 'bb'], dtype='string'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'labels_with_empty_component', 'type': 'string', 'length': 6, 'size': [2]},
    ]
  }
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('all_null_labels', (0,)): pd.Series([pd.NA, pd.NA], dtype='string'),
      ('all_null_labels', (1,)): pd.Series([pd.NA, pd.NA], dtype='string'),
    }),
    "Cannot determine length because column 'all_null_labels' contains only null values.",
  )

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('byte_labels', (0,)): [b'a', b'four'],
    ('byte_labels', (1,)): [b'three', b'bb'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'byte_labels', 'type': 'string', 'length': 5, 'size': [2]},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('counts', (0,)): pd.Series([1, pd.NA], dtype='Int64'),
    ('counts', (1,)): pd.Series([2, 3], dtype='Int64'),
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'counts', 'type': 'integer', 'size': [2]},
    ]
  }

  df = pd.DataFrame({
    'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
    ('event_times', (0,)): ['2023-001T00:00:00Z', '2023-002T00:00:01Z'],
    ('event_times', (1,)): ['2023-01-03T00:00:00Z', '2023-01-04T00:00:01Z'],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'event_times', 'type': 'isotime', 'length': 20, 'size': [2]},
    ]
  }

  # Indexed shape, completeness, and canonical ordering validation
  sparse_vector = pd.DataFrame({
    ('sparse_vector', (2,)): [1.0, 2.0],
    ('sparse_vector', (5,)): [3.0, 4.0],
  })
  assert_value_error(
    sparse_vector,
    "Parameter 'sparse_vector' columns must form a complete grid in canonical order.",
  )
  missing_component_vector = pd.DataFrame({
    ('vector', (0,)): [1.0, 2.0],
    ('vector', (2,)): [3.0, 4.0],
  })
  assert_value_error(
    missing_component_vector,
    "Parameter 'vector' columns must form a complete grid in canonical order.",
  )
  duplicate_component = pd.DataFrame(
    [
      ['2023-01-01T00:00:00Z', 1.0, 2.0, 3.0],
      ['2023-01-01T00:00:01Z', 4.0, 5.0, 6.0],
    ],
    columns=pd.Index([
      'Time', ('duplicate', (0,)), ('duplicate', (0,)), ('duplicate', (1,)),
    ], dtype=object),
  )
  assert_value_error(
    duplicate_component,
    "Parameter 'duplicate' columns must form a complete grid in canonical order.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('inconsistent', (0,)): [1.0, 2.0],
      ('inconsistent', (0, 0)): [3.0, 4.0],
    }),
    "Parameter 'inconsistent' has inconsistent index dimensions.",
  )
  assert_value_error(
    pd.DataFrame({
      'Time': ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'],
      ('singleton_dimension', (0, 0)): [1.0, 2.0],
      ('singleton_dimension', (0, 1)): [3.0, 4.0],
    }),
    "Parameter 'singleton_dimension' has invalid size [1, 2]; dimensions must be greater than 1.",
  )

  matrix_columns = _df_col_names('matrix', (3, 4))
  matrix = pd.DataFrame({
    column: [float(index), float(index + 1)]
    for index, column in enumerate(matrix_columns)
  })
  matrix.insert(0, 'Time', ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'])
  matrix.columns = pd.Index(['Time', *matrix_columns], dtype=object)
  assert _df_infer_meta(matrix) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'matrix', 'type': 'double', 'size': [3, 4]},
    ]
  }
  assert_value_error(
    matrix.loc[:, matrix_columns[::-1]],
    "Parameter 'matrix' columns must form a complete grid in canonical order.",
  )

  cube_columns = _df_col_names('cube', (2, 2, 2))
  cube = pd.DataFrame({
    column: [float(index), float(index + 1)]
    for index, column in enumerate(cube_columns)
  })
  cube.insert(0, 'Time', ['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z'])
  cube.columns = pd.Index(['Time', *cube_columns], dtype=object)
  assert _df_infer_meta(cube) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 20},
      {'name': 'cube', 'type': 'double', 'size': [2, 2, 2]},
    ]
  }

  # Integrated metadata inference
  df = pd.DataFrame({
    'Time': pd.to_datetime(['2023-01-01T00:00:00Z', '2023-01-01T00:00:01Z']),
    'count': [1, 2],
    'value': [1.5, 2.5],
    'label': ['a', 'long'],
    ('vector', (0,)): [3.0, 4.0],
    ('vector', (1,)): [5.0, 6.0],
  })
  assert _df_infer_meta(df) == {
    'parameters': [
      {'name': 'Time', 'type': 'isotime', 'length': 27},
      {'name': 'count', 'type': 'integer'},
      {'name': 'value', 'type': 'double'},
      {'name': 'label', 'type': 'string', 'length': 4},
      {'name': 'vector', 'type': 'double', 'size': [2]},
    ]
  }

  meta = _df_infer_meta(df)
  assert meta['parameters'][0]['type'] == 'isotime'
  assert meta['parameters'][1]['type'] == 'integer'
  assert meta['parameters'][2]['type'] == 'double'
  assert meta['parameters'][3]['type'] == 'string'
  assert meta['parameters'][4]['type'] == 'double'
  assert df[_df_columns(df, 'vector')].shape == (2, 3)  # Time + vector components
  assert df[_df_columns(df, 'vector')].columns.tolist() == ['Time', ('vector', (0,)), ('vector', (1,))]


def test_df_infer_meta_testdata():
  """Compare inferred DataFrame metadata with remote HAPI TestData metadata."""
  import pandas as pd
  samples = _samples()
  for version, dataset in samples:
    data, meta = samples[(version, dataset)]
    df = np2df(data, meta)
    meta_i = _df_infer_meta(df)
    assert len(meta_i['parameters']) == len(meta['parameters'])
    for parameter_i, parameter in zip(meta_i['parameters'], meta['parameters']):
      print(version, dataset, parameter['name'])
      assert parameter_i['name'] == parameter['name']
      assert parameter_i['type'] == parameter['type']

      if 'length' in parameter:
        assert 'length' in parameter_i
        if parameter['type'] == 'isotime':
          # Compare source timestamps up to millisecond precision.
          if parameter['length'] <= 24:
            assert parameter_i['length'] >= parameter['length']
            # Check that when converted to datetime, values are the same.
            time_i = pd.to_datetime(df[_df_columns(df, parameter_i['name'])].to_numpy().ravel(), utc=True, errors='coerce')
            time = pd.to_datetime(df[_df_columns(df, parameter['name'])].to_numpy().ravel(), utc=True, errors='coerce')
            assert time_i.equals(time)
        elif parameter['type'] == 'string':
          assert parameter_i['length'] <= parameter['length']
        else:
          assert parameter_i['length'] == parameter['length']

      if 'size' in parameter_i:
        assert 'size' in parameter
      if 'size' in parameter and parameter['size'] != [1]:
        assert 'size' in parameter_i
        assert parameter_i['size'] == parameter['size']


def test_np2df_isotime_columns():
  import numpy as np
  import pandas as pd
  from hapiclient import hapitime2datetime

  stamp = b'2001-002T03:04:05.123456Z'
  fill = b'0000-00-00T00:00:00Z'
  data = np.array([(stamp, [stamp, fill], 3)],
                  dtype=[('Time', 'S27'), ('events', 'S27', (2,)), ('count', 'i4')])
  meta = {'parameters': [
    {'name': 'Time', 'type': 'isotime'},
    {'name': 'events', 'type': 'isotime', 'size': [2], 'fill': fill.decode()},
    {'name': 'count', 'type': 'integer'},
  ]}
  for time_format, input_format in (('datetime', 'datetime64'), ('datetime64', 'datetime')):
    df = np2df(data, meta, time_format=time_format, nan_fill=True)
    expected = pd.Timestamp('2001-01-02T03:04:05.123456',
                            tz='UTC' if time_format == 'datetime' else None)
    assert df['Time'].iloc[0] == df[('events', (0,))].iloc[0] == expected
    missing = df[('events', (1,))]
    assert missing.isna().all()
    assert missing.dtype == df['Time'].dtype
    assert df['count'].iloc[0] == 3
    converted = hapitime2datetime(data, meta=meta, time_format=input_format)
    restored = np2df(converted, meta, time_format=time_format)
    assert restored['Time'].iloc[0] == restored[('events', (0,))].iloc[0] == expected
    assert restored[('events', (1,))].isna().all()
    if time_format == 'datetime':
      utc_dtype = pd.DatetimeTZDtype(unit='us', tz='UTC')
      assert all(restored[column].dtype == df[column].dtype == utc_dtype
                 for column in ('Time', ('events', (0,)), ('events', (1,))))
    assert list(restored.columns) == list(df.columns)
    assert restored['count'].iloc[0] == 3

  df_raw = np2df(data, meta, time_format=None)
  assert df_raw['Time'].iloc[0] == stamp
  assert df_raw[('events', (1,))].iloc[0] == fill
  df_subset = np2df(data, meta, parameters_exclude=['events'])
  assert list(df_subset.columns) == ['Time', 'count']


def test_np2df_empty():
  """Retain output columns and time dtypes with zero records."""
  import numpy as np
  import pandas as pd

  data = np.empty(0, dtype=[('Time', 'S24'), ('times', 'S24', (2,)), ('value', 'i4')])
  meta = {'parameters': [
    {'name': 'Time', 'type': 'isotime', 'length': 24},
    {'name': 'times', 'type': 'isotime', 'length': 24, 'size': [2], 'fill': '0001-01-01T00:00:00Z'},
    {'name': 'value', 'type': 'integer'},
  ]}
  columns = ['Time', ('times', (0,)), ('times', (1,)), 'value']
  for time_format in ('datetime', 'datetime64', None):
    df = np2df(data, meta, time_format=time_format, nan_fill=True)
    assert df.empty and list(df.columns) == columns
    if time_format is not None:
      assert pd.api.types.is_datetime64_any_dtype(df['Time'].dtype)
