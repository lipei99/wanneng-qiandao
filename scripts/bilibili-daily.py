# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.bilibili import daily

result = run(lambda: daily())
