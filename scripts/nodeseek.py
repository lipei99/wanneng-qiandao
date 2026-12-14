# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.community import nodeseek

result = run(lambda: nodeseek())
