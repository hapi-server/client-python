# See ../README.md for instructions on running tests.
import datetime
from hapiclient import datetime2hapitime

from util.get_logger import get_logger
logger = get_logger(__name__)

def test_datetime2hapitime():

    logger.info("test_datetime2hapitime()")

    dt = datetime.datetime(2000,1,1)

    logger.info("  Input datetime: {}".format(dt))
    hapi_time = datetime2hapitime(dt)
    logger.info("  Output HAPI time: {}".format(hapi_time))

    assert hapi_time == '2000-01-01T00:00:00.000000Z'


    dts = [datetime.datetime(2000,1,1), datetime.datetime(2000,1,2)]

    logger.info("  Input datetimes: {}".format(dts))
    hapi_times = datetime2hapitime(dts)
    logger.info("  Output HAPI times: {}".format(hapi_times))

    assert hapi_times[0] == '2000-01-01T00:00:00.000000Z'
    assert hapi_times[1] == '2000-01-02T00:00:00.000000Z'


def test_datetime2hapitime_utc_and_custom_format():
  import numpy as np

  aware = datetime.datetime(2000, 1, 1, 12, microsecond=123999,
                            tzinfo=datetime.timezone(datetime.timedelta(hours=2)))
  expected = '2000-01-01T10:00:00.123999Z'
  assert datetime2hapitime(aware) == expected
  assert datetime2hapitime((aware,)) == (expected,)
  np.testing.assert_array_equal(datetime2hapitime(np.array([aware])), [expected])
  assert datetime2hapitime(aware, time_fmt='%Y-%m-%dT%H:%M:%SZ') == '2000-01-01T10:00:00Z'


def test_datetime2hapitime_numpy_inputs():
  import numpy as np

  dt = np.datetime64('2000-01-01T00:00:00.123456789')
  expected = '2000-01-01T00:00:00.123456Z'
  assert datetime2hapitime(dt) == expected
  result = datetime2hapitime(np.array([[dt, dt]]))
  np.testing.assert_array_equal(result, [[expected, expected]])


if __name__ == '__main__':
    test_datetime2hapitime()
