from hapiclient.hapitime import datetime2hapitime


def time(data, meta, time_format='datetime'):
  """
  Convert isotime parameters in data returned by hapi() to Python datetime
  objects, NumPy datetime64 values, or fixed-width HAPI time bytes.

  Empty arrays retain the same field names and component shapes as nonempty
  arrays, with the requested time dtype.

  If time_format is 'datetime64', fill values are replaced with
  numpy.datetime64('NaT', 'us').
  """
  import numpy as np
  import pandas as pd

  from hapiclient import hapitime2datetime
  from hapiclient.hapitime import hapitime_format_str

  def trim_to_length(values, length):
    """Shorten time strings when needed, preserving the trailing Z."""
    if len(values[0]) > length:
      # Trim to length - 1 and append Z to all.
      values = values.astype(f'U{length}')
      values.view(np.uint32).reshape(values.shape + (length,))[..., -1] = ord('Z')

    return values

  allowed = ['datetime', 'datetime64', 'hapitime']
  if time_format not in allowed:
    raise ValueError(f"Unsupported time_format: {time_format}. Must be one of {allowed}.")

  isotime_names = []
  for parameter in meta['parameters']:
    name = parameter['name']
    if parameter['type'] == 'isotime':
      isotime_names.append(name)
      if not data[name].size:
        continue
      first_value = data[name].flat[0]
      if isinstance(first_value, (bytes, np.bytes_)):
        # Primary time parameter is stored as bytes in data (which was a
        # mistake that needs to be addressed factoring in backward compatibility).
        parameter['x_format'] = hapitime_format_str([first_value.decode('utf-8')])
      elif isinstance(first_value, str):
        parameter['x_format'] = hapitime_format_str([first_value])
  parameters_dict = {parameter['name']: parameter for parameter in meta['parameters']}

  if len(isotime_names) == 0:
    return data

  fields = []
  for name in data.dtype.names:
    field_dtype = data.dtype.fields[name][0]
    if name not in isotime_names:
      fields.append((name, field_dtype))
      continue

    subdtype = field_dtype.subdtype
    if time_format == 'hapitime':
      time_length = parameters_dict[name]['length']
      if subdtype is None:
        fields.append((name, f'S{time_length}'))
      else:
        _, shape = subdtype
        fields.append((name, f'S{time_length}', shape))
      continue

    dtype = 'datetime64[us]' if time_format == 'datetime64' else object
    if subdtype is None:
      fields.append((name, dtype))
    else:
      _, shape = subdtype
      fields.append((name, dtype, shape))

  converted = np.empty(data.shape, dtype=fields)
  if not data.size:
    return converted
  for name in data.dtype.names:
    if name not in isotime_names:
      converted[name] = data[name]
      continue

    dtype = data[name].dtype.type
    if issubclass(dtype, (np.bytes_, np.str_)):
      time_format_found = 'hapitime'
    elif issubclass(dtype, np.datetime64):
      time_format_found = 'datetime64'
    elif dtype is np.object_:
      time_format_found = 'datetime'
    else:
      raise ValueError(f"Unsupported dtype for isotime parameter {name}: {dtype}")

    if time_format_found == 'hapitime':
      if time_format == 'hapitime':
        converted[name] = data[name]
        continue
      if time_format == 'datetime':
        values = hapitime2datetime(data[name])
      if time_format == 'datetime64':
        values = pd.to_datetime(data[name].astype('U').ravel(), utc=True, errors='coerce')
        values = values.to_numpy(dtype='datetime64[us]').reshape(data[name].shape)

    if time_format_found == 'datetime':
      if time_format == 'hapitime':
        time_fmt = parameters_dict[name].get('x_format', None)
        values = datetime2hapitime(data[name], time_fmt=time_fmt)
        values = trim_to_length(values, parameters_dict[name]['length'])
      if time_format == 'datetime':
        converted[name] = data[name]
        continue
      if time_format == 'datetime64':
        values = pd.to_datetime(data[name].ravel(), utc=True)
        values = values.to_numpy(dtype='datetime64[us]').reshape(data[name].shape)

    if time_format_found == 'datetime64':
      if time_format == 'hapitime':
        time_fmt = parameters_dict[name].get('x_format', None)
        values = datetime2hapitime(data[name], time_fmt=time_fmt)
        fill = parameters_dict[name].get('fill')
        if fill is not None:
          values = np.where(np.isnat(data[name]), fill, values)
        values = trim_to_length(values, parameters_dict[name]['length'])
      if time_format == 'datetime':
        values = pd.to_datetime(data[name].ravel(), utc=True).to_pydatetime()
      if time_format == 'datetime64':
        converted[name] = data[name]
        continue

    values = values.reshape(data[name].shape)
    converted[name] = values

  return converted
