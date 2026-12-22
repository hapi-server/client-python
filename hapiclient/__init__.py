# Allow "from hapiclient import hapi"
from hapiclient.hapi import hapi

# Allow "from hapiclient import request2path"
from hapiclient.hapi import request2path

# Allow "from hapiclient import hapitime2datetime"
from hapiclient.hapitime import hapitime2datetime

# Allow "from hapiclient import datetime2hapitime"
from hapiclient.hapitime import datetime2hapitime

# Allow "from hapiclient import HAPIError"
from hapiclient.util import HAPIError

from hapiclient.log import log

from hapiclient.info import info

from hapiclient.capabilities import capabilities

from hapiclient import get

from hapiclient.reformat.np2df import np2df

from hapiclient.reformat.df2np import df2np

from hapiclient.reformat.np2csv import np2csv

from hapiclient.reformat.np2binary import np2binary


__version__ = '0.3.4'

import sys
import platform

if sys.version_info < (3, 10) and platform.system() == "Darwin":
    import warnings
    warnings.filterwarnings("ignore", message=".*urllib3.*OpenSSL.*")

