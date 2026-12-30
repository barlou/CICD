from __future__ import annotations
from typing import Any

class ResourceAdapter:
    main = "resource"
    def __init__(self, session: Any, region: str, tags: dict[str, str], mode: str) -> None:
        self.session, self.region, self.tags, self.mode = session, region, tags, mode
    
    def run(self, config: dict[str, Any], reporter: Any) -> None:
        raise NotImplementedError