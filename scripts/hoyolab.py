# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run, value
from checkins.mihoyo import hoyolab

result = run(lambda: hoyolab(value('games')))
