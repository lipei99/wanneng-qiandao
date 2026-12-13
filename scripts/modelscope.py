# SPDX-License-Identifier: AGPL-3.0-only
from checkins.common import run
from checkins.ai_platforms import modelscope

result = run(lambda: modelscope(False))
