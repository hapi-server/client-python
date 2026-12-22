"""Functions for manipulating HAPI times (restricted ISO 8601 strings)."""
import numpy as np
import pandas

from hapiclient.log import log
from hapiclient.util import HAPIError, error


def hapitime_reformat(form_to_match, given_form):
    """Reformat a given HAPI time to match format of another HAPI time.

    ``hapitime_reformat(match, given)`` truncates or pads ``given`` so that it has
    the same format as ``match``.

    This function allows for efficient subsetting of arrays of HAPI time
    strings. For example, to select all time elements after a time of ``start``,
    first convert ``start`` so that it has the same format as the elements of
    ``data['Time']``:

    ```python
    start = hapitime_reformat(data['Time'][0], start)
    ```

    Then subset the array:

    ```python
    data = data[data['Time'] >= start]
    ```

    This is much more efficient than converting ``data['Time']`` to ``datetime``
    objects and comparing them.

    Examples
    --------
    ```python
    from hapiclient.hapitime import hapitime_reformat

    hapitime_reformat('1989Z', '1989-01Z')  # '1989Z'
    hapitime_reformat('1989-001T00:00Z', '1999-01-21Z')  # '1999-021T00:00Z'
    ```
    """
    import isodate

    if 'T' in given_form:
        dt_given = isodate.parse_datetime(given_form)
    else:
        # Remove trailing Z b/c parse_date does not implement of date with
        # trailing Z, which is valid IS8601.
        dt_given = isodate.parse_date(given_form[0:-1])

    # Get format string, e.g., %Y-%m-%dT%H
    format_ref = hapitime_format_str([form_to_match])

    if '%f' in format_ref:
        form_to_match = form_to_match.strip('Z')
        form_to_match_fractional = form_to_match.split('.')[-1]
        form_to_match = ''.join(form_to_match.split('.')[:-1])

        given_form_fractional = '000000000'
        given_form_fmt = hapitime_format_str([given_form])
        given_form = given_form.strip('Z')

        if '%f' in given_form_fmt:
            given_form_fractional = given_form.split('.')[-1]
            given_form = ''.join(given_form.split('.')[:-1])

        converted = hapitime_reformat(form_to_match+'Z', given_form+'Z')
        converted = converted.strip('Z')

        converted_fractional = '{:0<{}.{}}'.format(given_form_fractional, 
                                                   len(form_to_match_fractional),
                                                   len(form_to_match_fractional))
        converted = converted + '.' + converted_fractional

        if 'Z' in format_ref:
            return converted + 'Z'

        return converted

    converted = dt_given.strftime(format_ref)

    if len(converted) > len(form_to_match):
        converted = converted[0:len(form_to_match)-1] + "Z"

    return converted


def hapitime_format_str(Time):
    """Determine the time format string for a HAPI timestamp.

    Examples
    --------
    ```python
    from hapiclient.hapitime import hapitime_format_str

    hapitime_format_str(['1989Z'])  # '%YZ'
    hapitime_format_str(['1989-347Z'])  # '%Y-%jZ'
    hapitime_format_str(['2002-03-04T05:06Z'])  # '%Y-%m-%dT%H:%MZ'
    ```
    """
    import re

    d = 0
    # Catch case where no trailing Z
    # Technically HAPI ISO 8601 must have trailing Z; See
    # https://github.com/hapi-server/data-specification/blob/master/
    # hapi-dev/HAPI-data-access-spec-dev.md#representation-of-time
    if not re.match(r".*Z$", Time[0]):
        d = 1

    # Parse date part
    # If h=True, then hour given.
    # If hm=True, then hour and minute are given.
    # If hms=True, then hour, minute, and second are given.
    (h, hm, hms) = (False, False, False)

    if len(Time[0]) == 4 or (len(Time[0]) == 5 and Time[0][-1] == "Z"):
        fmt = '%Y'
    elif re.match(r"[0-9]{4}-[0-9]{3}", Time[0]):
        # YYYY-DOY format
        fmt = "%Y-%j"
        if len(Time[0]) >= 12 - d:
            h = True
        if len(Time[0]) >= 15 - d:
            hm = True
        if len(Time[0]) >= 18 - d:
            hms = True
    elif re.match(r"[0-9]{4}-[0-9]{2}", Time[0]):
        # YYYY-MM-DD format
        fmt = "%Y-%m"
        if len(Time[0]) > 8:
            fmt = fmt + "-%d"
        if len(Time[0]) >= 14 - d:
            h = True
        if len(Time[0]) >= 17 - d:
            hm = True
        if len(Time[0]) >= 20 - d:
            hms = True
    else:
        # TODO: Also check for invalid time string lengths. Use JSON schema
        # regular expressions for allowed versions of ISO 8601.
        # https://github.com/hapi-server/verifier-nodejs/tree/master/schemas
        error(f'First time value {Time[0]} is not a valid HAPI Time')

    if h:
        fmt = fmt + "T%H"
    if hm:
        fmt = fmt + ":%M"
    if hms:
        fmt = fmt + ":%S"

    if re.match(r".*\.[0-9].*$", Time[0]):
        fmt = fmt + ".%f"
    if re.match(r".*\.$", Time[0]) or re.match(r".*\.Z$", Time[0]):
        fmt = fmt + "."

    if re.match(r".*Z$", Time[0]):
        fmt = fmt + "Z"

    return fmt


def hapitime2datetime(Time, *, meta=None, time_format='datetime', **kwargs):
    """Convert HAPI timestamps to Python datetimes or NumPy datetime64s.

    HAPI timestamps use a restricted form of ISO 8601. The HAPI client
    returns these timestamps as byte strings in the time field.

    Parameters
    ----------
    Time : str, bytes, list, or numpy.ndarray
        HAPI timestamp strings or byte strings, or a NumPy array returned by
        hapi().
    meta : dict, optional
        HAPI metadata, required for structured arrays. All fields declared
        as isotime are converted, and neither input is modified.
    time_format : {'datetime', 'datetime64'}, optional
        Return UTC-aware Python datetime objects (default) or NumPy
        datetime64[us] values representing UTC. For structured arrays,
        declared fill values become None or NaT, respectively.
    allow_missing_Z : bool, optional
        Whether to allow timestamps without a trailing ``Z``. The default
        is ``False``.

    Returns
    -------
    numpy.ndarray
        Converted data array. Multidimensional inputs retain their
        shape.

    Examples
    --------
    ```python
    import numpy as np
    from hapiclient import hapitime2datetime

    stamp = '1970-01-01T00:00:00.000Z'
    hapitime2datetime(stamp)
    hapitime2datetime([stamp])
    hapitime2datetime(np.array([stamp.encode('ascii')]))
    ```
    """
    import time
    import warnings
    from datetime import datetime

    if time_format not in ('datetime', 'datetime64'):
        raise ValueError("time_format must be 'datetime' or 'datetime64'")

    allow_missing_Z = kwargs.get('allow_missing_Z', False)
    if isinstance(Time, np.ndarray) and Time.dtype.names is not None:
        # When Time is data returned by hapi()
        return _convert_isotime_fields(Time, meta, time_format, allow_missing_Z)

    if isinstance(Time, list):
        Time = np.asarray(Time)
        if not all(isinstance(x, (np.str_, np.bytes_, str, bytes)) for x in Time):
            raise ValueError

    if not isinstance(Time, np.ndarray):
        Time = np.asarray([Time])

    if Time.size == 0:
        error('Time array is empty.' + '\n')

    reshape = False
    if Time.ndim > 1:
        reshape = True
        shape = Time.shape
        Time = Time.flatten()

    if isinstance(Time[0], np.bytes_):
        try:
            # Decode to text.
            Time = Time.astype('U')
        except (UnicodeDecodeError, ValueError) as e:
            error(f'Problem with time data. First value: {Time[0]}\nError message: {e}')

    tic = time.time()

    if not allow_missing_Z and Time[0][-1:] != "Z":
        error("HAPI Times must have trailing Z. First element of input Time "
               "array does not have trailing Z.")

    Time_0 = Time[0]
    pandas_major_version = int(pandas.__version__.split('.')[0])
    try:
        # This is the fastest conversion option. But it will fail on YYYY-DOY
        # format and other valid^* ISO 8601 dates such as 2001-01-01T00:00:03.Z
        # ^*Maybe not: https://github.com/hapi-server/client-python/issues/76
        #
        # When infer_datetime_format=True, a TimeStamp object is returned,
        # which is the reason for the to_pydatetime() call. (When format keyword
        # is used, a datetime object is returned.)
        #
        # Although all HAPI timestamps will have trailing Z, in some cases,
        # infer_datetime_format will not return a timezone-aware Timestamp. This
        # is the reason for the call to tz_convert(_utc()).
        #
        # TODO: Use hapitime_format_str() and pass this as format=...
        if pandas_major_version < 2:
            parsed_times = pandas.to_datetime(Time, infer_datetime_format=True).tz_convert(_utc())
        else:
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore', message='Could not infer format')
                parsed_times = pandas.to_datetime(Time).tz_convert(_utc())
    except (ValueError, TypeError):
        log(f"Fast Pandas date time parsing not possible. First date/time stamp = {Time_0}")
    else:
        missing = parsed_times.isna()
        if missing.any():
            index = missing.argmax()
            error(f"Could not parse time value {Time[index]!r} at Time[{index}]")
        if time_format == 'datetime64':
            Time = parsed_times.to_numpy(dtype='datetime64[us]')
        else:
            Time = parsed_times.to_pydatetime()
        if reshape:
            Time = np.reshape(Time, shape)
        toc = time.time() - tic
        log(f"Pandas processing time = {toc:.4f}s, first time = {Time_0}")
        return Time


    # Convert from Python byte literals to unicode strings
    # https://docs.scipy.org/doc/numpy/reference/generated/numpy.ndarray.astype.html
    # https://www.b-list.org/weblog/2017/sep/05/how-python-does-unicode/
    Time = Time.astype('U')
    # The new Time variable requires 4x more memory.
    # Could save memory at cost of speed by decoding at each iteration below, e.g.
    # Time[i] -> Time[i].decode('utf-8')

    use_datetime64 = time_format == 'datetime64'
    converted = np.empty(len(Time), dtype='datetime64[us]' if use_datetime64 else object)

    fmt = hapitime_format_str(Time)

    # TODO: Will using pandas.to_datetime here with fmt work?
    for i, stamp in enumerate(Time):
        if not allow_missing_Z and not stamp.endswith("Z"):
            error(f"HAPI Times must have trailing Z. Time[{i}] = {stamp} does not have trailing Z.")
        try:
            parsed = datetime.strptime(stamp, fmt)
        except ValueError:
            error(f'Could not parse time value {stamp} using {fmt}')
        else:
            # NumPy datetime64 represents UTC here without storing a timezone.
            converted[i] = parsed if use_datetime64 else parsed.replace(tzinfo=_utc())

    toc = time.time() - tic
    log(f"Manual processing time = {toc:.4f}s, Input = {Time[0]}, fmt = {fmt}")

    if reshape:
        converted = np.reshape(converted, shape)

    return converted


def _utc():
    from datetime import timezone
    # Can't use datetime.UTC alias until Python 3.11 is earliest supported version.
    return timezone.utc


def _convert_isotime_fields(data, meta, time_format, allow_missing_Z):
  if not isinstance(meta, dict) or not isinstance(meta.get('parameters'), list):
    raise TypeError("Structured arrays require HAPI metadata with a 'parameters' list")

  isotime = {
      param['name']:
          param for param in meta['parameters']
          if param['type'] == 'isotime'
    }

  names = data.dtype.names
  for name in isotime:
    if name not in names:
      raise ValueError(f"Metadata isotime parameter {name!r} is missing from the array")

  dtype = object if time_format == 'datetime' else np.dtype('datetime64[us]')
  fields = []
  for name in names:
    field_dtype = data.dtype.fields[name][0]
    if name in isotime:
      field_dtype = np.dtype((dtype, field_dtype.shape)) if field_dtype.subdtype else dtype
    fields.append((name, field_dtype))

  result = np.empty(data.shape, dtype=fields)
  missing = None if time_format == 'datetime' else np.datetime64('NaT', 'us')
  for name in names:
    values = data[name]
    if name not in isotime:
      result[name] = values
      continue
    if not values.size:
      continue

    fill = isotime[name].get('fill')
    valid = np.ones(values.shape, dtype=bool)
    if fill is not None:
      if values.dtype.kind != 'S':
        valid &= values != fill
      if values.dtype.kind in ('S', 'O'):
        valid &= values != fill.encode('ascii')

    result[name][~valid] = missing
    if valid.any():
      try:
        kwargs = {'time_format': time_format, 'allow_missing_Z': allow_missing_Z}
        result[name][valid] = hapitime2datetime(values[valid], **kwargs)
      except HAPIError as exc:
        raise HAPIError(f"Could not convert isotime parameter {name!r}: {exc}") from exc

  return result


def datetime2hapitime(dts, time_fmt=None):
  """Convert datetime values to UTC ISO 8601 strings.

  Naive datetimes are treated as UTC. The default format uses six
  fractional digits, truncating any sub-microsecond precision.

  Parameters
  ----------
  dts : datetime.datetime, numpy.datetime64, list, tuple, or numpy.ndarray
      ``datetime`` values to format.
  time_fmt : str or None
      Optional ``strftime`` format. If ``None``, use ``%Y-%m-%dT%H:%M:%S.%fZ``.

  Returns
  -------
  str, list, tuple, or numpy.ndarray
      Formatted timestamps. Lists and tuples retain their type, and arrays
      retain their shape.
  """
  import datetime

  if isinstance(dts, np.ndarray):
    try:
      timestamps = pandas.to_datetime(dts.ravel(), utc=True)
      if time_fmt is None:
        values = np.datetime_as_string(timestamps.values.astype('datetime64[us]'),
                                       unit='us', timezone='UTC').astype('U27')
        if timestamps.isna().any():
          values = np.where(timestamps.isna(), np.nan, values.astype(object))
      else:
        values = np.asarray(timestamps.strftime(time_fmt))
    except (TypeError, ValueError) as exc:
      msg = f"Could not convert NumPy array to HAPI time: {exc}"
      raise ValueError(msg) from exc
    return values.reshape(dts.shape)

  scalar = not isinstance(dts, (list, tuple))
  values = [dts] if scalar else dts
  hapi_times = []
  for dt in values:
    if isinstance(dt, np.datetime64):
      dt = dt.astype('datetime64[us]').astype(datetime.datetime)
    elif not isinstance(dt, datetime.datetime):
      msg = f"Expected a Python datetime object or datetime64 value, got {type(dt)}."
      raise TypeError(msg)
    elif dt.utcoffset() is not None:
      dt = dt.astimezone(_utc())

    if time_fmt is None:
      hapi_times.append(dt.replace(tzinfo=None).isoformat(timespec='microseconds') + 'Z')
    else:
      hapi_times.append(dt.strftime(time_fmt))

  if scalar:
    return hapi_times[0]
  return tuple(hapi_times) if isinstance(dts, tuple) else hapi_times
