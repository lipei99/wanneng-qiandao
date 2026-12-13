# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.raccoon import checkin

result = run(lambda: checkin())
