# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.cloud import quark

result = run(lambda: quark())
