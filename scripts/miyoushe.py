# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run, value
from checkins.mihoyo import checkin

result = run(lambda: checkin(value('games')))
