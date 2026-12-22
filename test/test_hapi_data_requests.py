# See ../README.md for instructions on running tests.
import shutil
from io import BytesIO

import pytest

from hapiclient.hapi import hapi

from util import compare, test_servers_list
from util.get_logger import get_logger
from util.test_servers_list import get_test_servers

logger = get_logger(__name__)

kwargs = {
    'cache': False,
    'usecache': False,
    'cachedir': '/tmp/hapi-data',
    'logging': False
}

serverbad = 'http://hapi-server.org/servers/TestData/xhapi'
server = 'http://hapi-server.org/servers/TestData2.0/hapi'


def _reader_run(run):

    def rmcache(cacheopt):
        shutil.rmtree(kwargs['cachedir'], ignore_errors=True)

    dataset = 'dataset1'

    opts = kwargs.copy()

    cacheopts = [
        {'cache': False, 'usecache': False},
        {'cache': True, 'usecache': False},
        {'cache': False, 'usecache': True}
    ]

    for cacheopt in cacheopts:
        opts.update(cacheopt)

        # Read one parameter
        if not cacheopt['usecache']:
            rmcache(cacheopt)
        assert compare.read(server, dataset, 'scalar', run, opts, logger=logger)


def test_reader_timing_short():
    logger.info("test_reader_timing_short()")
    _reader_run('short')


def test_time_format(monkeypatch):
  from datetime import datetime, timezone
  from importlib import import_module

  import numpy as np

  module = import_module('hapiclient.hapi')
  records = np.array([(b'2000-001T00:00:00Z', b'2000-002T00:00:00Z')],
                     dtype=[('Time', 'S20'), ('event', 'S20')])
  meta = {'parameters': [
    {'name': 'Time', 'type': 'isotime'},
    {'name': 'event', 'type': 'isotime'},
  ]}
  monkeypatch.setattr(module, 'data', lambda *args: (records, meta))
  args = (server, 'dataset', '', '2000-01-01Z', '2000-01-03Z')
  opts = {'usecache': True, 'format': 'csv'}

  raw, _ = hapi(*args, **opts)
  assert raw is records
  objects, _ = hapi(*args, time_format='datetime', **opts)
  assert objects['Time'][0] == datetime(2000, 1, 1, tzinfo=timezone.utc)
  native, actual_meta = hapi(*args, time_format='datetime64', **opts)
  assert native['event'][0] == np.datetime64('2000-01-02')
  assert native['event'].dtype == np.dtype('datetime64[us]')
  assert actual_meta == meta

  with pytest.raises(ValueError, match='time_format'):
    hapi(*args, time_format='invalid', **opts)


@pytest.mark.long
def test_reader_timing_long():
    logger.info("test_reader_timing_long()")
    _reader_run('long')


def test_discover_new_testdata_version(monkeypatch):
  def fetch(url, timeout):
    return BytesIO(b'''[
      {"id": "URLWatcher", "x_url": "https://example.org/watcher/hapi"},
      {"id": "TestData9.1", "x_url": "https://example.org/new/hapi/"}
    ]''')

  monkeypatch.setattr(test_servers_list, 'urlopen', fetch)
  get_test_servers.cache_clear()
  try:
    assert get_test_servers() == {'9.1': 'https://example.org/new/hapi'}
  finally:
    get_test_servers.cache_clear()


def test_all_test_servers():

    # Test that all test servers can be accessed and return something for a
    # request for all parameters for the sample time range.
    def test_server(server):
        from hapiclient import hapi
        from hapiclient.util import unicode_error_message

        dataset = 'dataset1'
        start   = '1970-01-01T00:00:00'
        stop    = '1970-01-01T00:01:00'

        # Get catalog with list of datasets
        catalog = hapi(server)
        for dataset in catalog['catalog']:

            if unicode_error_message(dataset['id']) != "":
                logger.warning("Skipping "+ str(dataset['id'].encode('utf-8')) + " due to " + unicode_error_message(dataset))
                continue

            id = dataset['id']
            # Get metadata for dataset to determine sampleStartDate and sampleStopDate
            info = hapi(server, id)

            # Use sampleStartDate and sampleStopDate from metadata if available.
            sampleStartDate = info.get('sampleStartDate', start)
            sampleStopDate = info.get('sampleStopDate', stop)

            # Request all parameters for dataset over time range
            data, meta = hapi(server, id, '', sampleStartDate, sampleStopDate, **kwargs)

    for server in get_test_servers().values():
        test_server(server)


def test_subset_short():

    dataset = 'dataset1'
    start = '1970-01-01'
    stop  = '1970-01-01T00:00:03'
    opts = {**kwargs, 'cache': True}

    opts['usecache'] = False

    # Request two subsets with empty cache. Common parts should be same.
    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    data, meta  = hapi(server, dataset, 'scalarint', start, stop, **opts)

    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    data2, meta2  = hapi(server, dataset, 'scalarint,vectorint', start, stop, **opts)

    ok = compare.equal(data, data2, names=['Time'])
    ok = ok and compare.equal(data, data2, names=['scalarint'])
    assert ok

    # Request all parameters and single parameter. Common parameter should be same.
    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    data, meta  = hapi(server, dataset, '', start, stop, **opts)

    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    data2, meta2  = hapi(server, dataset, 'vectorint', start, stop, **opts)

    ok = compare.equal(data, data2, names=['Time'])
    ok = ok and compare.equal(data, data2, names=['vectorint'])
    assert ok


    opts['usecache'] = True

    # Request two subsets, with the second request using the cache. Common
    # parts should be same.
    data, meta  = hapi(server, dataset, 'scalarint', start, stop, **opts)
    data2, meta2  = hapi(server, dataset, 'scalarint,vectorint', start, stop, **opts)

    ok = compare.equal(data, data2, names=['Time'])
    ok = ok and compare.equal(data, data2, names=['scalarint'])
    assert ok

    # Request all parameters and single parameter, with the single parameter
    # request using the cache with hot cache. Common parameter should be same.
    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    data, meta  = hapi(server, dataset, '', start, stop, **opts)
    data2, meta2  = hapi(server, dataset, 'vectorint', start, stop, **opts)

    ok = compare.equal(data, data2, names=['Time'])
    ok = ok and compare.equal(data, data2, names=['vectorint'])
    assert ok


def test_request2path():

    import platform

    from hapiclient.cache import request2path

    if platform.system() == 'Windows':
        p = request2path('http://server/dir1/dir2','xx','abc<>:"/|?*.','2000-01-01T00:00:00.Z','2000-01-01T00:00:00.Z','')
        assert p == 'server_dir1_dir2\\xx_abc@lt@@gt@@colon@@doublequote@@forwardslash@@pipe@@questionmark@@asterisk@._20000101T000000_20000101T000000'
    else:
        p = request2path('http://server/dir1/dir2','xx/yy','abc/123','2000-01-01T00:00:00.Z','2000-01-01T00:00:00.Z','')
        assert p == 'server_dir1_dir2/xx@forwardslash@yy_abc@forwardslash@123_20000101T000000_20000101T000000'


def test_unicode():

    from hapiclient.util import warning, unicode_error_message

    logger.info("test_unicode()")
    server   = 'http://hapi-server.org/servers/TestData3.1/hapi'
    datasets = ["dataset1-Aα☃"]

    run = 'short'

    opts = kwargs.copy()

    shutil.rmtree(opts['cachedir'], ignore_errors=True)
    for dataset in datasets:
        if unicode_error_message(dataset) != "":
            warning("Skipping "+ str(dataset.encode('utf-8')) + " due to " + unicode_error_message(dataset))
            continue
        meta = hapi(server, dataset)
        for p in meta['parameters']:

            # Read one parameter
            parameter = p['name']
            if unicode_error_message(parameter) != "":
                warning("Skipping "+ str(parameter.encode('utf-8')) + " due to " + unicode_error_message(parameter))
                continue

            assert compare.read(server, dataset, parameter, run, opts.copy(), logger=logger)
            assert compare.cache(server, dataset, parameter, opts.copy(), logger=logger)


def test_empty_response():
    from hapiclient import hapi

    server  = 'http://hapi-server.org/servers/TestData2.0/hapi'
    dataset = 'dataset1'

    # Time range with no data.
    start   = '1970-01-01T00:00:00.1Z'
    stop    = '1970-01-01T00:00:00.2Z'

    _kwargs = kwargs.copy()
    _kwargs['cache'] = False
    _kwargs['usecache'] = False
    data_csv, _ = hapi(server, dataset, '', start, stop, format='csv', **_kwargs)
    data_bin, _ = hapi(server, dataset, '', start, stop, format='binary', **_kwargs)

    assert len(data_csv) == 0
    assert compare.equal(data_csv, data_bin)

    for i in range(2):
        _kwargs = kwargs.copy()
        _kwargs['cache'] = True
        _kwargs['usecache'] = True
        data_bin, _ = hapi(server, dataset, '', start, stop, format='binary', **_kwargs)

        assert len(data_csv) == 0
        assert compare.equal(data_csv, data_bin)


if __name__ == '__main__':
    test_empty_response()
    test_subset_short()
    test_reader_timing_short()
    test_reader_timing_long()
    test_all_test_servers()
    test_subset_short()
    test_request2path()
    test_unicode()
