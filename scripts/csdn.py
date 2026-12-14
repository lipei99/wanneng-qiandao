# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.community import csdn

result = run(lambda: csdn())
