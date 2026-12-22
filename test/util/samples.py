from util.test_servers_list import get_test_servers

USECACHE = True
def _samples(versions=None, parameters=''):
  """Fetch samples for every dataset in the selected HAPI TestData versions."""

  from hapiclient import hapi

  servers = get_test_servers()
  if versions is None:
    versions = servers

  samples = {}
  for version in versions:
    server = servers[version]
    datasets = [entry['id'] for entry in hapi(server, usecache=USECACHE)['catalog']]

    for dataset in datasets:
      samples[(version, dataset)] = _sample(version=version, dataset=dataset, parameters=parameters)

  return samples


def _sample(version='2.0', dataset=None, parameters=''):
  """Fetch one TestData sample and its metadata for the selected HAPI version."""
  from hapiclient import hapi

  server = get_test_servers()[version]
  if dataset is None:
    dataset = hapi(server, usecache=USECACHE)['catalog'][0]['id']

  start = '1970-01-01Z'
  stop = '1970-01-01T00:00:11Z'
  if version == '3.2':
    info = hapi(server, dataset)
    start = info['startDate']
    stop = info['stopDate']

  return hapi(server, dataset, parameters, start, stop, usecache=USECACHE)
