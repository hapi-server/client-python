"""Discover published HAPI TestData servers for integration tests."""

import json
import re
from functools import lru_cache
from urllib.request import urlopen


@lru_cache(maxsize=1)
def get_test_servers():
  """Return a mapping of TestData versions to their published URLs."""
  url = 'https://hapi-server.org/meta/abouts-test.json'
  with urlopen(url, timeout=30) as response:
    entries = json.load(response)

  servers = {}
  for entry in entries:
    match = re.fullmatch(r'TestData([0-9]+(?:\.[0-9]+)+)', entry['id'])
    if match:
      servers[match[1]] = entry['x_url'].rstrip('/')
  if not servers:
    raise ValueError(f'No TestData servers listed at {url}')
  return servers
