def np2df(data, meta, time_format='datetime', nan_fill=False, parameters_include=None, parameters_exclude=None, name_map=None):
  """Convert output of hapi() to a pandas DataFrame.

  Parameters
  ----------
  data : numpy.ndarray
      Structured array returned by hapiclient.hapi().

  meta : dict
      Metadata returned by hapiclient.hapi().

  time_format : str or None
      Format for all isotime columns. Use
      'datetime' (default) for UTC-aware pandas timestamps, 'datetime64'
      for timezone-naive timestamps representing UTC, or None to keep the
      original HAPI time values.

  nan_fill : bool
      For integer parameters, convert to double and replace fill values with numpy.nan.

      For double parameters, replace fill values with numpy.nan.

      For isotime parameters, replace declared fill values with NaT when
      time_format is not None.

  parameters_include : list or None
      List of parameter names to include. If None, include all parameters.

  parameters_exclude : list or None
      List of parameter names to exclude. If None, exclude no parameters.

  name_map : dict or None
      Dictionary mapping original parameter names to new names.

  Examples
  --------
  ```python
  import hapiclient as hc

  server = 'https://hapi-server.org/servers/TestData2.0/hapi'
  dataset = 'dataset1'
  parameters = 'scalar'
  start = '1970-01-01Z'
  stop = '1970-01-01T00:00:11Z'
  data, meta = hc.hapi(server, dataset, parameters, start, stop)
  df = hc.np2df(data, meta)
  print(df.head(3))
  ```

  Output:

  ```text
                         Time    scalar
  0 1970-01-01 00:00:00+00:00  0.000000
  1 1970-01-01 00:00:01+00:00  0.005236
  2 1970-01-01 00:00:02+00:00  0.010472
  ```
  """

  import pandas
  dfs = []

  if not 'parameters' in meta:
    raise ValueError("meta must be a dictionary with a 'parameters' key")
  if len(meta['parameters']) == 0:
    raise ValueError("meta['parameters'] must contain at least one parameter")
  if time_format not in (None, 'datetime', 'datetime64'):
    raise ValueError("time_format must be None, 'datetime', or 'datetime64'")

  # Primary time parameter
  time_name = meta['parameters'][0]['name']
  names = [p['name'] for p in meta['parameters']]

  if parameters_include is not None and parameters_exclude is not None:
    # Check for overlap between parameters_include and parameters_exclude
    intersect = set(parameters_include) & set(parameters_exclude)
    if intersect:
      coda = "in both parameters_include and parameters_exclude"
      if len(intersect) == 1:
        msg = f"Parameter '{intersect.pop()}' is {coda}"
      else:
        msg = f"Parameters {list(intersect)} are {coda}"
      raise ValueError(msg)

  if parameters_include is not None:
    for name_include in parameters_include:
      # If parameter in parameters_include but not in meta['parameters'], raise error
      if name_include not in names:
        msg = f"Parameter '{name_include}' in parameters_include is not one of {names}"
        raise ValueError(msg)
    if time_name not in parameters_include:
      # Always include time parameter
      parameters_include = parameters_include.copy()
      parameters_include.append(time_name)

  if parameters_exclude is not None:
    for name_exclude in parameters_exclude:
      if name_exclude not in names:
        # If parameter name in parameters_exclude but not in meta['parameters']
        msg = f"Parameter '{name_exclude}' in parameters_exclude is not one of {names}"
        raise ValueError(msg)

  if name_map is not None:
    for name in name_map:
      msg_o = f"Name {name} in name_map does not match a"
      if parameters_include is not None and name not in parameters_include:
        msg = f"{msg_o} name in parameters_include ({parameters_include})"
        raise ValueError(msg)
      elif name not in names:
        msg = f"{msg_o} parameter name ({names})"
        raise ValueError(msg)

  for parameter in meta['parameters']:
    name = parameter['name']

    if parameters_include is not None and name not in parameters_include:
      # only include parameters in parameters_include
      continue
    if parameters_exclude is not None and name in parameters_exclude:
      # exclude parameters in parameters_exclude
      continue

    param_data = data[name]
    fill = parameter.get('fill') if nan_fill else None
    is_time = parameter['type'] == 'isotime'
    if is_time and time_format is not None:
      already_converted = param_data.dtype.kind == 'M' or (
        param_data.dtype.kind == 'O'
        and pandas.api.types.infer_dtype(param_data.ravel(), skipna=True)
        in ('datetime', 'datetime64', 'empty')
      )
      if not already_converted:
        param_data = _nan_fill(data[[name]], 'isotime', fill, time_format=time_format)
    elif not is_time and fill is not None:
      param_data = _nan_fill(param_data, parameter['type'], fill)

    col_names = _df_col_names(name, param_data.shape[1:])
    data_flat = param_data.reshape(param_data.shape[0], len(col_names))
    if is_time and time_format is not None:
      columns = {}
      for column, values in zip(col_names, data_flat.T):
        series = pandas.Series(values)
        if time_format == 'datetime':
          if series.isna().all():
            series = pandas.Series(index=series.index, dtype='datetime64[us]').dt.tz_localize('UTC')
          elif pandas.api.types.is_datetime64_dtype(series.dtype):
            series = series.astype('datetime64[us]').dt.tz_localize('UTC')
          elif isinstance(series.dtype, pandas.DatetimeTZDtype):
            series = series.astype('datetime64[us, UTC]')
        elif not pandas.api.types.is_datetime64_dtype(series.dtype):
          utc = pandas.to_datetime(series, utc=True)
          series = pandas.Series(utc.to_numpy(dtype='datetime64[us]'))
        columns[column] = series
      time_df = pandas.DataFrame(columns)
      time_df.columns = col_names
      dfs.append(time_df)
    else:
      dfs.append(pandas.DataFrame(data_flat, columns=col_names))

  df = pandas.concat(dfs, axis=1)

  _rename_columns(df, name_map)

  return df


def _df_col_names(name, size) -> list:
  """Return a scalar column name or indexed names for array components.

  Example:
  >>> _df_col_names('scalar', [1])
  ['scalar']
  >>> _df_col_names('vector', [2])
  [('vector', (0,)), ('vector', (1,))]
  >>> _df_col_names('matrix', [2, 2])
  [('matrix', (0, 0)), ('matrix', (0, 1)), ('matrix', (1, 0)), ('matrix', (1, 1))]
  """

  import itertools

  if len(size) == 0 or (len(size) == 1 and size[0] == 1):
    col_names = [name]
  else:
    # Generate all index combinations for given size. For example,
    # if size = (2, 3), components = [range(2), range(3)]
    components = [range(size[i]) for i in range(len(size))]

    # Expand to all combinations of indices.
    # itertools.product([range(2), range(3)]) returns
    # [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]
    index_tuples = list(itertools.product(*components))

    # Create column names as (param_name, index_tuple) for each index combination
    col_names = [(name, idx_tuple) for idx_tuple in index_tuples]

  return col_names


def _rename_columns(df, name_map):
  """Rename columns of a HAPI DataFrame according to name_map.

  For columns with index subscripts, e.g. ('matrix', (0, 0)), only modify the
  parameter name, leaving the index tuple unchanged.

  Parameters
  ----------
  df : pandas.DataFrame
      The DataFrame whose columns are to be renamed.
  name_map : dict
      A dictionary mapping old column names to new column names.
  """

  if name_map is None:
    return

  col_names = df.columns
  col_names_new = []
  for col in col_names:
    if isinstance(col, tuple):
      col_new = (name_map.get(col[0], col[0]),) + col[1:]
    else:
      col_new = name_map.get(col, col)
    col_names_new.append(col_new)

  df.columns = col_names_new
  df.rename(columns=dict(zip(col_names, col_names_new)), inplace=True)


def _nan_fill(data, param_type, fill_value, *, time_format='datetime'):
  """Replace numeric fills or convert a structured isotime field with an optional fill."""
  import numpy as np

  if param_type == 'isotime':
    from hapiclient import hapitime2datetime

    name = data.dtype.names[0]
    # Mask fills before parsing, including the unparseable 0000-00-00T00:00:00Z.
    meta = {'parameters': [{'name': name, 'type': 'isotime', 'fill': fill_value}]}
    return hapitime2datetime(data, meta=meta, time_format=time_format)[name]

  if param_type == 'integer':
    param_data = np.where(data == int(fill_value), np.nan, data)
  elif param_type == 'double':
    param_data = np.where(data == float(fill_value), np.nan, data)
  else:
    raise ValueError(f"Data has unsupported type: {param_type}")

  return param_data
