import json
from datetime import datetime

def write_metadata(output_path, metadata_dict):
    metadata_dict["created_at"] = datetime.now().isoformat()
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(metadata_dict, f, indent=4, ensure_ascii=False)

