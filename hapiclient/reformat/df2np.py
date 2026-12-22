def df2np(df, meta=None):
  """Convert Pandas DataFrame to NumPy structured array.

  Args:
      df (pandas.DataFrame): Input DataFrame to convert.

      meta (dict, optional): HAPI info metadata for the output array. If
          omitted, infer it from the DataFrame. If supplied, it must agree
          with the inferred field names, order, types, and shapes from df.

          For 'string' fields, meta['length'] sets the fixed-width Unicode dtype
          (e.g., length=12 produces 'U12' instead of an inferred 'U3').

          For 'isotime' fields, meta['length'] sets the fixed-width byte string
          dtype. Timestamps that exceed this width are shortened without
          rounding, preserving the trailing Z and complete date/time components.
          Without metadata, datetime columns are serialized as 27-byte UTC
          timestamps with microsecond precision. Naive datetimes are treated
          as UTC. Missing secondary datetimes require a declared fill value.

  Returns:
      numpy.ndarray: HAPI NumPy structured array with named fields
  """
  import datetime
  import re

  import numpy as np
  import pandas as pd
  from hapiclient.hapitime import datetime2hapitime

  if not isinstance(df, (pd.DataFrame, pd.Series)):
    raise TypeError(f"Input must be a pandas DataFrame, got {type(df)}")

  if df.empty:
    raise ValueError("Input DataFrame is empty")

  meta_i = _df_infer_meta(df)

  use_meta_lengths = meta is not None
  if meta is None:
    meta = meta_i
  else:
    if len(meta_i['parameters']) != len(meta['parameters']):
      msg = (f"Number of parameters in meta ({len(meta['parameters'])}) does "
             f"not match inferred meta ({len(meta_i['parameters'])})")
      raise ValueError(msg)

    names = [param['name'] for param in meta['parameters']]
    names_i = [param['name'] for param in meta_i['parameters']]
    if set(names) != set(names_i):
      # Check that given parameter names match inferred parameter names
      msg = (f"Parameter names in meta ({names}) do not match inferred meta "
             f"({names_i})")
      raise ValueError(msg)
    else:
      # Check that given parameter names match inferred parameter names in order
      if names != names_i:
        msg = (f"Parameter order in meta ({names}) does not match inferred "
               f"meta ({names_i})")
        raise ValueError(msg)

    # Check that inferred parameter metadata matches given metadata
    for i, param_i in enumerate(meta_i['parameters']):
      param = meta['parameters'][i]
      for key in ['name', 'type', 'length', 'size']:

        if key == 'size' and param.get(key, [1]) == param_i.get(key, [1]):
          continue

        if key in param_i and key not in param:
          msg = f"Parameter '{key}' missing in given meta for {param_i['name']}"
          raise ValueError(msg)

        if key in param and key not in param_i:
          msg = f"Parameter '{key}' in given meta not in inferred meta for {param['name']}"
          raise ValueError(msg)

        if (key == 'length' and param['type'] == 'string' and param[key] >= param_i[key]):
          continue

        if key == 'length' and param['type'] == param_i['type'] == 'isotime':
          continue

        if key in param and param[key] != param_i[key]:
          msg = (f"Parameter '{key}' mismatch for {param['name']}: "
                 f"given meta has {param[key]}, inferred meta has {param_i[key]}")
          raise ValueError(msg)

  if not isinstance(meta, dict) or 'parameters' not in meta:
    raise ValueError("meta must be a dictionary with a 'parameters' key")

  if not isinstance(meta['parameters'], list) or len(meta['parameters']) == 0:
    raise ValueError("meta['parameters'] must be a non-empty list")

  for parameter in meta['parameters']:
    if 'name' not in parameter or 'type' not in parameter:
      msg = "Each parameter in meta['parameters'] must have 'name' and 'type' keys"
      raise ValueError(msg)

    if parameter['type'] == 'isotime' and 'length' not in parameter:
      raise ValueError("isotime parameters must have a 'length' key")

    if parameter['type'] == 'string' and 'length' not in parameter:
      raise ValueError("string parameters must have a 'length' key")

    types_known = ['string', 'integer', 'double', 'isotime']
    if parameter['type'] not in types_known:
      msg = (
              f"Unsupported parameter type: {parameter['type']} for parameter "
              f"{parameter['name']}. Supported types are: {types_known}."
      )
      raise ValueError(msg)

    a = 'size' in parameter
    b = isinstance(parameter.get('size'), list)
    c = all(isinstance(s, int) and s > 0 for s in parameter.get('size', []))
    if a and not (b and c):
      msg = (
              f"Parameter {parameter['name']} has invalid 'size' field. "
              "Must be a list of positive integers."
      )
      raise ValueError(msg)

  if meta['parameters'][0]['type'] != 'isotime':
    msg = "The first parameter in meta['parameters'] must be of type 'isotime'"
    raise ValueError(msg)

  def isotime_values(column, parameter):
    values = column.to_numpy()
    present = column.notna().to_numpy()
    native = pd.api.types.is_datetime64_any_dtype(column.dtype)
    if not native and not (
      present.any() and isinstance(values[present.argmax()], (datetime.datetime, np.datetime64))
    ):
      return values

    formatted = np.empty(values.shape, dtype=object)
    if not present.all():
      fill = parameter.get('fill')
      if fill is None:
        raise ValueError(f"Missing datetimes in parameter {parameter['name']!r} require a fill value")
      formatted[~present] = fill
    if present.any():
      if native:
        formatted[present] = datetime2hapitime(values[present])
      else:
        formatted[present] = datetime2hapitime(values[present].tolist())
    return formatted

  # Convert parameters from list of parameter dicts to dict with keys of
  # parameter name and values of parameter dicts.
  parameters = {param['name']: param for param in meta['parameters']}

  dtypes = []
  for name, parameter in parameters.items():

    if parameter['type'] in ['string', 'isotime']:
      length = parameter.get('length', None)
      if 'length' not in parameter or isinstance(length, int) is False or length <= 0:
        msg = f"Parameter {name} of type '{parameter['type']}' must have a "
        msg += "positive integer 'length' field in meta."
        raise ValueError(msg)

      if parameter['type'] == 'string':
        dtype = (name, f'U{length}')
      elif parameter['type'] == 'isotime':
        dtype = (name, f'S{length}')

    if parameter['type'] == 'integer':
      dtype = (name, 'int32')

    if parameter['type'] == 'double':
      dtype = (name, 'float64')

    # Determine the shape of the parameter from meta
    size = parameter.get('size', [])

    if len(size) == 0 or len(size) == 1 and size[0] == 1:
      # Scalar parameter
      dtypes.append(dtype)
    else:
      # Multidimensional parameter - flatten the shape for structured array
      dtypes.append((dtype[0], dtype[1], tuple(size)))

  data = np.empty(len(df), dtype=dtypes)
  for name, parameter in parameters.items():
    if name in df.columns:
      columns = [name]
    else:
      columns = [col for col in df.columns if isinstance(col, tuple) and col[0] == name]

    if parameter['type'] == 'isotime':
      values = [isotime_values(df[column], parameter) for column in columns]
      values = (values[0] if len(values) == 1 else np.column_stack(values)).reshape(data[name].shape)
    else:
      values = df[columns].to_numpy().reshape(data[name].shape)

    if use_meta_lengths and parameter['type'] == 'isotime':
      length = parameter['length']
      values = np.asarray(values)
      if values.dtype.kind not in 'SU' or values.dtype.itemsize > length:
        def fit_timestamp(value):
          if not isinstance(value, (str, bytes)) or len(value) <= length:
            return value

          stamp = value.decode('ascii') if isinstance(value, bytes) else value
          limit = length - 1
          # A width can split a fractional second, but not a date or time component.
          for digits in reversed(list(re.finditer(r'[0-9]+', stamp))):
            if digits.end() <= limit:
              return stamp[:digits.end()] + 'Z'
            if 0 < digits.start() < limit and stamp[digits.start() - 1] == '.':
              return stamp[:limit] + 'Z'
          raise ValueError(f"Length {length} is too short for isotime parameter '{name}'")

        values = np.asarray([fit_timestamp(value) for value in values.flat], dtype=object).reshape(values.shape)

    data[name] = values

  return data


def _df_infer_meta(df):
  """Infer HAPI parameter metadata from a Pandas DataFrame.

  Returns a dictionary with a 'parameters' key containing a list of parameter
  metadata dictionaries. The parameter dictionaries contain 'name', 'type', and
  and, if appropriate, 'length' and 'size' keys.

  The first column must be a scalar primary time parameter represented by
  datetime values or strings or UTF-8 bytes that parse as HAPI time. The
  primary time column cannot contain missing values.

  Integer columns must fit in int32. Floating-point columns infer as double,
  and Boolean columns are not supported.

  String length is the maximum UTF-8 encoded byte length in the column. Text
  that looks like HAPI time must parse as HAPI time and then infers as isotime.
  Datetime columns infer as isotime with length 27.

  Indexed parameters use canonical, complete, zero-based tuple labels. For
  example, columns ('vector', (0,)) and ('vector', (1,)) infer size [2].
  """
  import datetime
  import numpy as np
  import pandas as pd

  from hapiclient import hapitime2datetime
  from .np2df import _df_col_names

  if not isinstance(df, pd.DataFrame):
    raise TypeError(f"Input must be a pandas DataFrame, got {type(df)}")

  if df.empty:
    raise ValueError("Input DataFrame is empty")

  primary_time_values = df.iloc[:, 0]
  if primary_time_values.isna().any():
    raise ValueError("Primary time column cannot contain missing values.")

  def infer_type(values, name):
    """Infer a HAPI parameter type and, for text, its UTF-8 byte length."""
    dtype = values.dtype

    if pd.api.types.is_bool_dtype(dtype):
      raise ValueError(f"Boolean column '{name}' is not supported.")

    if pd.api.types.is_datetime64_any_dtype(dtype):
      return {'name': name, 'type': 'isotime', 'length': 27}

    if pd.api.types.is_integer_dtype(dtype):
      if values.dropna().empty:
        return {'name': name, 'type': 'integer'}
      values_min = values.min()
      values_max = values.max()
      limits = np.iinfo(np.int32)
      if values_min < limits.min or values_max > limits.max:
        msg = (f"Integer column '{name}' cannot be represented as int32 (HAPI "
               "only supports int32 b/c JSON only supports 32-bit integers).")
        raise ValueError(msg)
      return {'name': name, 'type': 'integer'}

    if pd.api.types.is_float_dtype(dtype):
      return {'name': name, 'type': 'double'}

    non_null = values.dropna()
    if non_null.empty:
      raise ValueError(f"Cannot determine length because column '{name}' contains only null values.")

    first_value = non_null.iloc[0]
    if isinstance(first_value, (datetime.datetime, np.datetime64)):
      if not all(type(value) is type(first_value) for value in non_null):
        raise ValueError(f"Column '{name}' has mixed object value types.")
      return {'name': name, 'type': 'isotime', 'length': 27}

    if not isinstance(first_value, (str, bytes, np.bytes_)):
      msg = (f"Unsupported values in column '{name}': expected numeric, "
             "datetime, bytes, or string values.")
      raise TypeError(msg)

    if pd.api.types.infer_dtype(non_null, skipna=True) not in {'string', 'bytes', 'unicode'}:
      raise ValueError(f"Column '{name}' has mixed object value types.")

    if isinstance(first_value, (bytes, np.bytes_)):
      try:
        strings = non_null.str.decode('utf-8')
      except UnicodeDecodeError as e:
        raise ValueError(f"Column '{name}' contains invalid UTF-8 bytes: {e}") from e
    else:
      strings = non_null
    length = int(strings.str.encode('utf-8').str.len().max())
    if length == 0:
      raise ValueError(f"Cannot determine length because column '{name}' contains only empty strings.")
    hapi_time = strings.str.match(r'^\d{4}-(?:\d{2}|\d{3})(?:-|T|Z)').all()
    if hapi_time:
      try:
        hapitime2datetime(strings.tolist())
        return {'name': name, 'type': 'isotime', 'length': length}
      except Exception as e:
        raise ValueError(f"Column '{name}' looks like HAPI time but cannot be parsed: {e}")

    return {'name': name, 'type': 'string', 'length': length}

  def infer_component_parameters(values, name):
    """Infer component metadata, borrowing a sibling type for null-only columns."""
    component_parameters = []
    deferred_components = []
    for index in range(values.shape[1]):
      component = values.iloc[:, index]
      dtype = component.dtype
      dtype_determines_type = (
        pd.api.types.is_bool_dtype(dtype)
        or pd.api.types.is_datetime64_any_dtype(dtype)
        or pd.api.types.is_integer_dtype(dtype)
        or pd.api.types.is_float_dtype(dtype)
      )
      if component.dropna().empty and not dtype_determines_type:
        component_parameters.append(None)
        deferred_components.append(index)
      else:
        component_parameters.append(infer_type(component, name))

    if not deferred_components:
      return component_parameters

    inferred_component = next(
      (component for component in component_parameters if component is not None),
      None,
    )
    if inferred_component is None:
      return [
        infer_type(values.iloc[:, index], name)
        for index in range(values.shape[1])
      ]

    for index in deferred_components:
      component_parameters[index] = inferred_component.copy()
      if 'length' in component_parameters[index]:
        component_parameters[index]['length'] = 0

    return component_parameters

  def group_columns():
    """Group scalar and indexed columns by HAPI parameter name."""
    groups = {}
    for column in df.columns:
      if isinstance(column, str):
        name = column
        indices = None
      elif (
        isinstance(column, tuple)
        and len(column) == 2
        and isinstance(column[0], str)
        and isinstance(column[1], tuple)
        and len(column[1]) > 0
        and all(isinstance(index, int) and not isinstance(index, bool) and index >= 0 for index in column[1])
      ):
        name = column[0]
        indices = column[1]
      else:
        raise ValueError(f"Unsupported DataFrame column name: {column!r}")

      if name in groups and indices is None and any(index is None for _, index in groups[name]):
        raise ValueError(f"Column name {name!r} appears more than once.")
      if name not in groups:
        groups[name] = []
      groups[name].append((column, indices))
    return groups

  groups = group_columns()
  parameters = []
  for name, columns in groups.items():

    indices = [index for _, index in columns]
    if any(index is None for index in indices) and any(index is not None for index in indices):
      raise ValueError(f"'{name}' is the name of a scalar and set of indexed columns.")
    if indices == [(0,)]:
      raise ValueError(f"Use scalar column name {name!r} instead of {columns[0][0]!r}.")

    values = df[[column for column, _ in columns]]
    if any(values.iloc[:, index].dtype != values.iloc[:, 0].dtype for index in range(1, values.shape[1])):
      raise ValueError(f"Parameter '{name}' has columns with different dtypes.")

    component_parameters = infer_component_parameters(values, name)
    parameter = component_parameters[0]
    if any(component['type'] != parameter['type'] for component in component_parameters[1:]):
      raise ValueError(f"Parameter '{name}' has columns with different inferred types.")

    if parameter['type'] == 'isotime':
      datetime_types = {
        type(non_null.iloc[0])
        for index in range(values.shape[1])
        if not (non_null := values.iloc[:, index].dropna()).empty
        and isinstance(non_null.iloc[0], (datetime.datetime, np.datetime64))
      }
      if len(datetime_types) > 1:
        raise ValueError(f"Parameter '{name}' mixes datetime representations.")
      string_kinds = {
        inferred_dtype
        for index in range(values.shape[1])
        if (
          inferred_dtype := pd.api.types.infer_dtype(
            values.iloc[:, index].dropna(),
            skipna=True,
          )
        ) in {'string', 'bytes', 'unicode'}
      }
      if datetime_types and string_kinds:
        raise ValueError(f"Parameter '{name}' mixes datetime and string representations.")

    if parameter['type'] in ['string', 'isotime']:
      component_kinds = [
        'bytes' if pd.api.types.infer_dtype(values.iloc[:, index].dropna(), skipna=True) == 'bytes' else 'text'
        for index in range(values.shape[1])
        if not values.iloc[:, index].dropna().empty
      ]
      if len(set(component_kinds)) > 1:
        raise ValueError(f"Parameter '{name}' mixes text and byte string components.")

    if 'length' in parameter:
      parameter['length'] = max(component['length'] for component in component_parameters)

    if indices[0] is not None:
      dimensions = len(indices[0])
      if any(len(index) != dimensions for index in indices):
        raise ValueError(f"Parameter '{name}' has inconsistent index dimensions.")

      size = [max(index[dimension] for index in indices) + 1 for dimension in range(dimensions)]
      if 1 in size:
        raise ValueError(f"Parameter '{name}' has invalid size {size}; dimensions must be greater than 1.")
      expected_columns = _df_col_names(name, size)
      actual_columns = [column for column, _ in columns]
      if actual_columns != expected_columns:
        msg = f"Parameter '{name}' columns must form a complete grid in canonical order."
        msg += f"\nOrder given: {actual_columns}"
        msg += f"\nOrder required: {expected_columns}"
        raise ValueError(msg)
      parameter['size'] = size

    parameters.append(parameter)

  if isinstance(df.columns[0], tuple):
    raise TypeError("First column of DataFrame must be the primary time parameter, which must be scalar.")
  if parameters[0]['type'] != 'isotime':
    raise ValueError("The first DataFrame column must be of type that resolves to an isotime parameter.")

  return {'parameters': parameters}
