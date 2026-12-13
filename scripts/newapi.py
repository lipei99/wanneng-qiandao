# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.newapi import checkin

result = run(lambda: checkin())
