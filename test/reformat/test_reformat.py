from hapiclient.reformat.reformat import reformat
from util.test_servers_list import get_test_servers


def test_reformat_binary_wire_records():
  """Serialize contiguous and strided wire records without consulting metadata."""
  import struct

  import numpy as np

  timestamp = b'2020-01-01T00:00:00.000Z'
  records = [(timestamp, 1, 2.5), (timestamp, -2, 3.5)]
  data = np.array(records, dtype=[('Time', 'S24'), ('count', '<i4'), ('real', '<f8')])
  expected = [struct.pack('<24sid', *record) for record in records]
  assert reformat(data, 'binary', None) == b''.join(expected)
  assert reformat(data[::-1], 'binary', None) == b''.join(reversed(expected))
  assert reformat(data[:0], 'binary', None) == b''


def test_reformat_csv_array_fields():
  """Write vector and matrix components as separate CSV columns."""
  import csv

  import numpy as np

  data = np.array(
    [(b'2020-01-01T00:00:00Z', [1, 2], [[3, 4], [5, 6]])],
    dtype=[('Time', 'S20'), ('vector', 'i4', (2,)), ('matrix', 'i4', (2, 2))],
  )
  meta = {'parameters': [
    {'name': 'Time', 'type': 'isotime', 'length': 20},
    {'name': 'vector', 'type': 'integer', 'size': [2]},
    {'name': 'matrix', 'type': 'integer', 'size': [2, 2]},
  ]}
  header, row = csv.reader(reformat(data, 'csv', meta).splitlines())
  assert len(header) == len(row) == 7
  assert row == ['2020-01-01T00:00:00Z', '1', '2', '3', '4', '5', '6']
  assert list(csv.reader(reformat(data[:0], 'csv', meta).splitlines())) == [header]


def test_reformat_testdata():
  """Compare CSV records in wire layout with the server's raw binary response."""
  import numpy as np
  import requests
  from hapiclient import hapi
  from hapiclient.util import query_name

  dataset = 'dataset1'
  start = '1970-01-01Z'
  stop = '1970-01-01T00:00:11Z'
  compared = []
  for version, server in get_test_servers().items():
    capabilities = requests.get(f'{server}/capabilities', timeout=30)
    capabilities.raise_for_status()
    if 'binary' not in capabilities.json().get('outputFormats', []):
      continue
    if not any(entry['id'] == dataset for entry in hapi(server)['catalog']):
      continue
    parameters = ''
    if version == '2.1':
      # This server includes CSV quotes around vectorstring values in its binary response.
      parameters = ','.join(
        param['name'] for param in hapi(server, dataset)['parameters'][1:]
        if param['name'] != 'vectorstring'
      )
    # The default CSV parser can round doubles differently from the server.
    data, meta = hapi(
      server, dataset, parameters, start, stop, format='csv', method='numpy',
      cache=False, usecache=False,
    )
    # The CSV client returns Unicode for HAPI string fields.
    strings = {
      param['name']: param['length'] for param in meta['parameters']
      if data[param['name']].dtype.kind == 'U'
    }
    if strings:
      dtype = [
        (name, f'S{strings[name]}' if name in strings else kind, *shape)
        for name, kind, *shape in data.dtype.descr
      ]
      wire = np.empty(data.shape, dtype=dtype)
      for name in data.dtype.names:
        wire[name] = np.char.encode(data[name], 'utf-8') if name in strings else data[name]
      data = wire
    params = {
      query_name(meta, 'dataset'): dataset,
      query_name(meta, 'start'): start,
      query_name(meta, 'stop'): stop,
      'format': 'binary',
    }
    if parameters:
      params['parameters'] = parameters
    response = requests.get(f'{server}/data', params=params, timeout=30)
    response.raise_for_status()
    label = f'TestData{version}/{dataset}'
    assert response.headers['Content-Type'].split(';')[0] == 'application/octet-stream', label
    assert len(data) > 0 and response.content, f'{label}: empty response'
    result = reformat(data, 'binary', meta)
    assert result == response.content, (
      f'{label}: binary output differs from the server response '
      f'({len(result)} vs. {len(response.content)} bytes)'
    )
    compared.append(version)
  assert compared, f'No TestData server supports binary output for {dataset}'
