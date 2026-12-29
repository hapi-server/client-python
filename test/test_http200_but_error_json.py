"""HTTP success can still carry a HAPI error (issue #105)."""

from io import BytesIO
import json

import pytest
import urllib3

from hapiclient import HAPIError, hapi
from hapiclient.get import get_binary, get_csv
from hapiclient.util import open_data, urlopen


SERVER = 'https://example.org/hapi'


def respond(monkeypatch, body, content_type='application/json', status=200):
    response = urllib3.HTTPResponse(
        body=BytesIO(body), status=status, headers={'Content-Type': content_type},
        preload_content=False)
    monkeypatch.setattr(urllib3.PoolManager, 'request', lambda *a, **kw: response)
    return response


def test_catalog_error_is_not_cached(monkeypatch, tmp_path):
    respond(monkeypatch, b'{"status":{"code":1500,"message":"Catalog unavailable"}}')
    with pytest.raises(HAPIError, match=r'1500.*Catalog unavailable') as exc:
        hapi(SERVER, cache=True, cachedir=str(tmp_path))
    assert SERVER + '/catalog' in str(exc.value)
    assert not any(path.is_file() for path in tmp_path.rglob('*'))


@pytest.mark.parametrize('status', [
    {'code': 1200, 'message': 'OK'},
    {'code': 1201, 'message': 'OK - no data for time range'},
    {'code': 2000, 'message': 'Server extension'},
    None,
])
def test_successful_metadata(monkeypatch, status):
    result = {'catalog': []}
    if status is not None:
        result['status'] = status
    respond(monkeypatch, json.dumps(result).encode())
    assert hapi(SERVER, cache=False) == result


def test_error_without_message(monkeypatch):
    respond(monkeypatch, b'{"status":{"code":"1406"}}')
    with pytest.raises(HAPIError, match='1406'):
        urlopen(SERVER + '/info?dataset=unknown', parse_json=True)


def test_http_error_keeps_server_message(monkeypatch):
    respond(monkeypatch, b'{"status":{"code":1406,"message":"Unknown dataset"}}', status=404)
    with pytest.raises(HAPIError, match='404.*Unknown dataset'):
        urlopen(SERVER + '/info?dataset=unknown', parse_json=True)


@pytest.mark.parametrize('media_type', ['text/csv', 'application/octet-stream'])
def test_data_is_still_streamed(monkeypatch, media_type):
    response = respond(monkeypatch, b'2001-01-01Z', media_type)
    assert open_data(SERVER + '/data') is response
    assert response.tell() == 0
    assert response.read() == b'2001-01-01Z'


def test_mislabelled_csv(monkeypatch):
    row = b'2001-01-01Z,1\n'
    respond(monkeypatch, row)
    assert open_data(SERVER + '/data').read() == row


def test_no_data_status_is_not_a_record(monkeypatch):
    respond(monkeypatch, b'{"status":{"code":1201,"message":"No data"}}')
    assert open_data(SERVER + '/data').read() == b''


@pytest.mark.parametrize('get_data', [get_csv, get_binary])
@pytest.mark.parametrize('cache', [True, False])
def test_error_instead_of_data(monkeypatch, tmp_path, get_data, cache):
    # Without a status check the binary reader can mistake this for five records.
    body = b'{"status":{"code":1406,"message":"Unknown dataset"}}'.ljust(55)
    respond(monkeypatch, body, 'application/json; charset=utf-8')
    fmt = 'csv' if get_data is get_csv else 'binary'
    opts = dict(cache=cache, cachedir=str(tmp_path), method='', format=fmt)
    meta = {'HAPI': '3.2', 'parameters': [{'name': 'Time', 'type': 'isotime', 'length': 11}]}
    with pytest.raises(HAPIError, match=r'1406.*Unknown dataset'):
        get_data(meta, SERVER, 'unknown', '', '2001-01-01', '2001-01-02', opts)
    assert not any(path.is_file() for path in tmp_path.rglob('*'))
