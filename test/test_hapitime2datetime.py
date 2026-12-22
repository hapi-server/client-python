# See ../README.md for instructions on running tests.
from hapiclient import hapitime2datetime

from util.get_logger import get_logger
logger = get_logger(__name__)


def _assert_utc(dt):
  assert dt.tzinfo is not None
  assert dt.utcoffset().total_seconds() == 0


def test_api():
  import numpy

  expected = '1970-01-01T00:00:00.000000Z'

  logger.info("test_api()")

  times = [
    '1970-01-01T00:00:00.000Z',
    ['1970-01-01T00:00:00.000Z'],
    numpy.array(['1970-01-01T00:00:00.000Z']),
    b'1970-01-01T00:00:00.000Z',
    [b'1970-01-01T00:00:00.000Z'],
    numpy.array([b'1970-01-01T00:00:00.000Z'])
  ]

  for Time in times:
    logger.debug("  Testing hapitime2datetime(" + str(Time) + ")")
    t = hapitime2datetime(Time)
    assert isinstance(t, numpy.ndarray)
    assert t.shape == (1,)
    assert t[0].strftime("%Y-%m-%dT%H:%M:%S.%fZ") == expected
    _assert_utc(t[0])


def test_array_shape_and_order():
  from datetime import datetime, timezone

  import numpy

  stamps = numpy.array(['2001-01-02T00:00:00Z', '2001-01-01T00:00:00Z'])
  expected = [
    datetime(2001, 1, 2, tzinfo=timezone.utc),
    datetime(2001, 1, 1, tzinfo=timezone.utc),
  ]
  for shape in ((2,), (2, 1), (1, 2)):
    result = hapitime2datetime(stamps.reshape(shape))
    assert result.shape == shape
    assert result.ravel().tolist() == expected


def test_allow_missing_z():
  from datetime import datetime, timezone

  result = hapitime2datetime('2001-01-01T00:00:00', allow_missing_Z=True)
  assert result.tolist() == [datetime(2001, 1, 1, tzinfo=timezone.utc)]


def test_datetime64():
  import numpy as np

  expected = np.array([['2001-01-02T03:04:05.123456']], dtype='datetime64[us]')
  for stamp in ('2001-01-02T03:04:05.123456Z', '2001-002T03:04:05.123456Z'):
    result = hapitime2datetime(np.array([[stamp]]), time_format='datetime64')
    assert result.dtype == expected.dtype
    np.testing.assert_array_equal(result, expected)


def test_structured_array():
  from copy import deepcopy
  from datetime import datetime, timezone

  import numpy as np
  import pytest

  stamp = b'2001-001T00:00:00Z'
  fill = b'0000-00-00T00:00:00Z'
  records = np.array(
    [[(stamp, [stamp, fill], 7), (stamp, [fill, fill], 8)]],
    dtype=[('t', 'S20'), ('events', 'S20', (2,)), ('count', '<i4')],
  )
  meta = {'parameters': [
    {'name': 't', 'type': 'isotime'},
    {'name': 'events', 'type': 'isotime', 'fill': fill.decode()},
    {'name': 'count', 'type': 'integer'},
  ]}
  before = records.copy()
  original_meta = deepcopy(meta)
  expected = datetime(2001, 1, 1, tzinfo=timezone.utc)

  with pytest.raises(TypeError, match='require HAPI metadata'):
    hapitime2datetime(records)

  objects = hapitime2datetime(records, meta=meta)
  assert objects.dtype.names == records.dtype.names
  assert objects.shape == records.shape
  assert objects['t'].tolist() == [[expected, expected]]
  assert objects['events'].tolist() == [[[expected, None], [None, None]]]
  np.testing.assert_array_equal(objects['count'], records['count'])
  assert objects['count'].dtype == records['count'].dtype

  native = hapitime2datetime(records, meta=meta, time_format='datetime64')
  assert native['events'].dtype == np.dtype('datetime64[us]')
  assert native['events'][0, 0, 0] == np.datetime64('2001-01-01')
  np.testing.assert_array_equal(np.isnat(native['events']), [[[False, True], [True, True]]])
  empty = hapitime2datetime(records[:, :0], meta=meta, time_format='datetime64')
  assert empty.dtype == native.dtype
  assert empty['events'].shape == (1, 0, 2)
  np.testing.assert_array_equal(records, before)
  assert meta == original_meta


def test_structured_array_error_identifies_field():
  import numpy as np
  import pytest
  from hapiclient import HAPIError

  data = np.array([(b'2001-367T00:00:00Z',)], dtype=[('events', 'S20')])
  meta = {'parameters': [{'name': 'events', 'type': 'isotime'}]}
  with pytest.raises(HAPIError, match="isotime parameter 'events'"):
    hapitime2datetime(data, meta=meta, time_format='datetime64')


def test_reject_undeclared_missing_timestamps():
  import numpy as np
  import pytest
  from hapiclient import HAPIError

  stamp = '2001-01-02T03:04:05Z'
  meta = {'parameters': [{'name': 'events', 'type': 'isotime', 'fill': None}]}
  for invalid in ('', 'NaT'):
    with pytest.raises(HAPIError, match=r'Time\[1\]'):
      hapitime2datetime([stamp, invalid], allow_missing_Z=True)

    data = np.array([(stamp,), (invalid,)], dtype=[('events', 'S20')])
    with pytest.raises(HAPIError, match=r"isotime parameter 'events'.*Time\[1\]"):
      hapitime2datetime(data, meta=meta, time_format='datetime64')

  with pytest.raises(HAPIError, match='trailing Z'):
    hapitime2datetime('')


def test_parsing():

  logger.debug("test_parsing()")

  expected = '1989-01-01T00:00:00.000000Z'

  dts = [
      "1989Z",

      "1989-01Z",

      "1989-001Z",
      "1989-01-01Z",

      "1989-001T00Z",
      "1989-01-01T00Z",

      "1989-001T00:00Z",
      "1989-01-01T00:00Z",

      "1989-001T00:00:00.Z",
      "1989-01-01T00:00:00.Z",

      "1989-01-01T00:00:00.0Z",
      "1989-001T00:00:00.0Z",

      "1989-01-01T00:00:00.00Z",
      "1989-001T00:00:00.00Z",

      "1989-01-01T00:00:00.000Z",
      "1989-001T00:00:00.000Z",

      "1989-01-01T00:00:00.0000Z",
      "1989-001T00:00:00.0000Z",

      "1989-01-01T00:00:00.00000Z",
      "1989-001T00:00:00.00000Z",

      "1989-01-01T00:00:00.000000Z",
      "1989-001T00:00:00.000000Z"
  ]

  for i in range(len(dts)):
    logger.debug("  Testing hapitime2datetime('" + str(dts[i]) + "')")
    t = hapitime2datetime(dts[i])
    assert t[0].strftime("%Y-%m-%dT%H:%M:%S.%fZ") == expected
    _assert_utc(t[0])


def test_error_conditions():
  from hapiclient import HAPIError

  logger.info("test_error_conditions()")

  Time = "1999"
  logger.info("  Checking that hapitime2datetime('" + str(Time) + "') throws HAPIError")
  try:
    hapitime2datetime(Time)
  except HAPIError:
    pass
  else:
    assert False, "HAPIError not raised for hapitime2datetime(" + str(Time) + ")."


  Time = "2001-01-01T00:00:00"
  logger.info("  Checking that hapitime2datetime('" + str(Time) + "', allow_missing_Z=False) throws HAPIError")
  try:
    hapitime2datetime(Time, allow_missing_Z=False)
  except HAPIError:
    pass
  else:
    assert False, "HAPIError not raised for hapitime2datetime(" + str(Time) + ", allow_missing_Z=False)."


def test_warning_conditions():

  import io
  import logging

  logger.info("test_warning_conditions()")

  stream = io.StringIO()
  handler = logging.StreamHandler(stream)
  logger2 = logging.getLogger("hapiclient")
  logger2.setLevel(logging.DEBUG)
  logger2.addHandler(handler)
  logger2.propagate = False

  try:
    Time = "2001-001T00:00:00Z"
    hapitime2datetime(Time)
    output = stream.getvalue()
    expected = "Fast Pandas date time parsing not possible"
    assert expected in output, f"Expected {expected!r} in log output, got:\n{output}"
  finally:
    logger2.removeHandler(handler)
    logger2.propagate = True


if __name__ == '__main__':
  test_api()
  test_array_shape_and_order()
  test_allow_missing_z()
  test_parsing()
  test_error_conditions()
  test_warning_conditions()
