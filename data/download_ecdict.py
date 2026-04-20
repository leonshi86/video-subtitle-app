# download_ecdict.py
import csv
import json
import urllib.request

url = "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv"

def download_dict():
    print("Downloading ECDICT...")
    urllib.request.urlretrieve(url, "ecdict.csv")
    print("Done! Converting to JSON...")

def convert_to_json():
    data = {}
    with open("ecdict.csv", "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            word = row["word"].lower()
            data[word] = {
                "phonetic": row.get("phonetic", ""),
                "pos": row.get("pos", ""),
                "cn": row.get("translation", ""),
                "en": row.get("definition", ""),
                "example": row.get("example", ""),
            }
    with open("ecdict_full.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Converted! Total:", len(data), "words")
    print("Output: ecdict_full.json")

if __name__ == "__main__":
    download_dict()
    convert_to_json()