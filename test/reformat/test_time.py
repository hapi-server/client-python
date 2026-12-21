from hapiclient.reformat.time import time as convert_time
from util.compare import _compare_np_arrays
from util.samples import _sample


def test_convert_time():
  """Check round trips between HAPI time, datetime, and datetime64."""
  import datetime
  import numpy as np

  #data, meta = _sample(parameters='scalariso')
  data, meta = _sample()

  # Test hapitime => {datetime, datetime64} => hapitime
  data_dt_from_ht = convert_time(data, meta, time_format='datetime')
  data_dt64_from_ht = convert_time(data, meta, time_format='datetime64')

  data_ht_from_dt = convert_time(data_dt_from_ht, meta, time_format='hapitime')
  data_ht_from_dt64 = convert_time(data_dt64_from_ht, meta, time_format='hapitime')

  _compare_np_arrays(data, data_ht_from_dt)
  _compare_np_arrays(data, data_ht_from_dt64)

  # Test datetime => datetime64 => haptime
  data_dt64_from_dt = convert_time(data_dt_from_ht, meta, time_format='datetime64')
  data_ht_from_dt = convert_time(data_dt64_from_dt, meta, time_format='hapitime')
  _compare_np_arrays(data, data_ht_from_dt)

  # Test datetime64 => datetime => haptime
  data_dt_from_dt64 = convert_time(data_dt64_from_ht, meta, time_format='datetime')
  data_ht_from_dt64 = convert_time(data_dt_from_dt64, meta, time_format='hapitime')
  _compare_np_arrays(data, data_ht_from_dt64)

  # Test the three identity conversions.
  _compare_np_arrays(data, convert_time(data, meta, time_format='hapitime'))
  _compare_np_arrays(data_dt_from_ht, convert_time(data_dt_from_ht, meta, time_format='datetime'))
  _compare_np_arrays(data_dt64_from_ht, convert_time(data_dt64_from_ht, meta, time_format='datetime64'))

  unicode_meta = {
    'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 20}]
  }
  unicode_data = np.array(
    [('1970-01-01T00:00:00Z',), ('1970-01-01T00:00:01Z',)],
    dtype=[('Time', 'U20')],
  )
  unicode_datetime = convert_time(unicode_data, unicode_meta, time_format='datetime')
  unicode_hapitime = convert_time(unicode_datetime, unicode_meta, time_format='hapitime')
  assert unicode_hapitime.dtype['Time'] == 'S20'
  assert np.array_equal(unicode_hapitime['Time'], unicode_data['Time'].astype('S20'))

  vector_meta = {
    'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 20, 'size': [2]}]
  }
  vector_data = np.array(
    [(['1970-01-01T00:00:00Z', '1970-01-01T00:00:01Z'],)],
    dtype=[('Time', 'U20', (2,))],
  )
  vector_datetime64 = convert_time(vector_data, vector_meta, time_format='datetime64')
  assert vector_datetime64['Time'].shape == (1, 2)
  vector_hapitime = convert_time(vector_datetime64, vector_meta, time_format='hapitime')
  assert np.array_equal(vector_hapitime['Time'], vector_data['Time'].astype('S20'))

  trimmed_meta = {
    'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 20, 'x_format': '%Y-%m-%dT%H:%M:%S.%fZ'}]
  }
  trimmed_data = np.array(
    [(datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc),)],
    dtype=[('Time', object)],
  )
  trimmed_hapitime = convert_time(trimmed_data, trimmed_meta, time_format='hapitime')
  assert trimmed_hapitime['Time'][0] == b'1970-01-01T00:00:00Z'

  fill_meta = {
    'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 20, 'fill': '0001-01-01T00:00:00Z', 'x_format': '%Y-%m-%dT%H:%M:%SZ'}]
  }
  fill_data = np.array([(np.datetime64('NaT', 'us'),)], dtype=[('Time', 'datetime64[us]')])
  fill_hapitime = convert_time(fill_data, fill_meta, time_format='hapitime')
  assert fill_hapitime['Time'][0] == b'0001-01-01T00:00:00Z'

  no_isotime_data = np.array([(1,)], dtype=[('value', 'i4')])
  no_isotime_meta = {'parameters': [{'name': 'value', 'type': 'integer'}]}
  assert convert_time(no_isotime_data, no_isotime_meta, time_format='datetime') is no_isotime_data

  try:
    convert_time(data, meta, time_format='invalid')
  except ValueError:
    pass
  else:
    raise AssertionError('Expected unsupported time_format to raise ValueError.')

  unsupported_data = np.array([(1,)], dtype=[('Time', 'i4')])
  unsupported_meta = {'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 20}]}
  try:
    convert_time(unsupported_data, unsupported_meta, time_format='datetime')
  except ValueError:
    pass
  else:
    raise AssertionError('Expected unsupported isotime dtype to raise ValueError.')


def test_convert_time_empty():
  """Retain time field shapes and dtypes with zero records."""
  import numpy as np

  data = np.empty(0, dtype=[('Time', 'S24'), ('times', 'S24', (2,)), ('value', 'i4')])
  meta = {'parameters': [
    {'name': 'Time', 'type': 'isotime', 'length': 24},
    {'name': 'times', 'type': 'isotime', 'length': 24, 'size': [2], 'fill': '0001-01-01T00:00:00Z'},
    {'name': 'value', 'type': 'integer'},
  ]}
  for time_format, dtype in [('datetime', object), ('datetime64', 'datetime64[us]'), ('hapitime', 'S24')]:
    array = convert_time(data, meta, time_format)
    assert array.shape == (0,) and array.dtype.names == data.dtype.names
    assert array['Time'].dtype == array['times'].dtype == np.dtype(dtype)
    assert array['times'].shape == (0, 2) and array['value'].dtype == data['value'].dtype
