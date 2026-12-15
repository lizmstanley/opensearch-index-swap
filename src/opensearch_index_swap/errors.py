class IndexSwapError(Exception):
    pass


class InvalidIndexNameError(IndexSwapError):
    def __init__(self, name: str) -> None:
        super().__init__(f"index-swap: invalid index or alias name {name!r}")
        self.name = name


class BulkLoadError(IndexSwapError):
    def __init__(self, index: str, failed_count: int) -> None:
        super().__init__(f"index-swap: {failed_count} documents failed to load into {index}")
        self.index = index
        self.failed_count = failed_count


class IndexNotGreenError(IndexSwapError):
    def __init__(self, index: str) -> None:
        super().__init__(f"index-swap: {index} did not reach green health")
        self.index = index


class CountDropError(IndexSwapError):
    def __init__(self, index: str, new_count: int, live_count: int) -> None:
        super().__init__(f"index-swap: {index} has {new_count} documents, live has {live_count}")
        self.index = index
        self.new_count = new_count
        self.live_count = live_count


class CountMismatchError(IndexSwapError):
    def __init__(self, source: str, target: str, source_count: int, target_count: int) -> None:
        super().__init__(
            f"index-swap: clone {target} has {target_count} documents, {source} has {source_count}"
        )
        self.source = source
        self.target = target
        self.source_count = source_count
        self.target_count = target_count


class NoPreviousVersionError(IndexSwapError):
    def __init__(self, alias: str) -> None:
        super().__init__(f"index-swap: no previous version of {alias} to roll back to")
        self.alias = alias


class NotAConcreteIndexError(IndexSwapError):
    def __init__(self, name: str) -> None:
        super().__init__(f"index-swap: {name} is not an existing index")
        self.name = name
