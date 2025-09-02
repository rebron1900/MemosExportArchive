# MemosExportArchive
The script will read the meoms.json file you saved in the same directory and generate an archive package compliant with the Mastodon specification, which can then be imported using GTS's import tool at https://github.com/VyrCossont/slurp.


# Fetching Memos Data
You can directly use tools like Postman or Hoppscotch to request like the Memos API URL:

```
https://memos.1900.live/api/v1/memo?creatorUsername=1900&limit=99999999
```

Set the request header with the access token obtained from the backend to retrieve all Memos data.
