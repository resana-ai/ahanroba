from ahanroba_common.jsontypes import extension_pattern

ARCHIVES = (".zip",)
SPREADSHEETS = (".xlsx", ".xls", ".csv")
STRUCTURED = (".json",)
DOCUMENTS = (
    ".pdf",
    ".docx",
    ".doc",
    ".rtf",
    ".odt",
    ".txt",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".tif",
    ".tiff",
)
SUPPORTED = ARCHIVES + SPREADSHEETS + STRUCTURED + DOCUMENTS
NAME_PATTERN = extension_pattern(SUPPORTED)
