# Emby

Header `X-Emby-Token`, or `api_key` in the query. Base `http://<host>:<port>`, with no version. `<EMBY>` below is what `emby_root()` in `scripts/emby_log.py` finds.

## Keys

In `<EMBY>\programdata\data\authentication.db`, table `Tokens_2`: `AccessToken`, `AppName`, `UserId`. A row with a `UserId` is a person's session, not a key. Sonarr and Radarr each have a key of their own. Make one with an admin's token: `POST /emby/Auth/Keys?App=<name>`, then `GET /emby/Auth/Keys` for its value. Make a new one for each new use instead of sharing an app's. Logins are per user, under `/Users`.

## Libraries

`GET /Library/VirtualFolders` gives each library's `Name`, `Locations`, `CollectionType`, `ItemId` and `Guid`.

**Adding a folder,** `POST /Library/VirtualFolders/Paths`, wants `id=<Guid>`. With `name=` or the `ItemId` it answers 500 and `Unrecognized Guid format`. `add_emby_library_path` takes the library's name and finds the `Guid`.

## The scan after an import

Sonarr and Radarr each have a connection of the implementation `MediaBrowser`, named `Emby`: `host`, `port`, `apiKey`, `updateLibrary` true, `notify` false, on download, upgrade, rename and the deletes. `POST /notification/test` comes first. Emby logs none of these calls, so the proof is that test answering 200, and the key answering `GET /emby/System/Info`.

## When it answers 500

Read the log before you try something else: the .NET stack names the call that failed. `uv run scripts/emby_log.py --grep <word>` prints it. For another PC, copy that one file there and run it there ([remote.md](remote.md)).
