# -*- coding: utf-8 -*-
# @Time : 2022/12/03 16:42
# @Author : huangwb8; Suzuran
# @File : myblog.py
# @Function: Update an existing post in WordPress with a local Markdown file
# @Software: VSCode
# @Reference: original

# ===============================Dependency
from m2w import read_json_as_dict, up
import sys
import asyncio
import time


# ===============================Parameters
# Please adjust the parameters according to the actual situation.

# The path of the config folder, where contains user.json and legacy*.json
path_m2w = "./"

# Whether to force uploading a new post.
force_upload = False

# Whether to report running messages.
verbose = True

# Whether to update the last update time of the post. Only work in REST API mode.
last_update_time_change = True

# Retry time when meeting failure
max_retries = 10

# Rate limiting & resumable progress (REST API mode)
rate_limit_enabled = True
request_delay = 0.8
batch_size = 10
batch_delay = 3.0
max_429_retries = 5
initial_backoff = 2.0
progress_enabled = True
progress_file = None


# ===============================Program
async def main():
    path_user_json = path_m2w + "/config/user.json"
    websites = read_json_as_dict(path_user_json)

    for i in websites:
        website = websites[i]

        domain = website["domain"]
        username = website["username"]
        path_markdown = website["path_markdown"]
        post_metadata = website["post_metadata"]
        path_legacy_json = path_m2w + website["path_legacy_json"] + "_" + i + ".json"

        use_rest_api = (
            "application_password" in website
            and len(website["application_password"]) > 3
        )
        if not use_rest_api and "password" not in website:
            print("API or password are missing. Please add one of them. Stop m2w!")
            sys.exit(0)
        elif not use_rest_api and "password" in website:
            rest_api = False
            application_password = None
            password = website["password"]
        elif use_rest_api and "password" in website:
            print(
                "Warning: You have REST API. Password would be ignored. You can remove password in the 'user.json' to make the use of m2w safer!"
            )
            rest_api = True
            application_password = website["application_password"]
            password = None
        else:
            rest_api = True
            application_password = website["application_password"]
            password = None

        print("========Website: " + i)
        await up(
            path_markdown=path_markdown,
            path_legacy_json=path_legacy_json,
            domain=domain,
            username=username,
            password=password,
            application_password=application_password,
            post_metadata=post_metadata,
            last_update_time_change=last_update_time_change,
            force_upload=force_upload,
            verbose=verbose,
            rest_api=rest_api,
            max_retries=max_retries,
            rate_limit_enabled=rate_limit_enabled,
            request_delay=request_delay,
            batch_size=batch_size,
            batch_delay=batch_delay,
            max_429_retries=max_429_retries,
            initial_backoff=initial_backoff,
            progress_enabled=progress_enabled,
            progress_file=progress_file,
        )


if __name__ == "__main__":
    start = time.time()
    asyncio.run(main())
    end = time.time()
    print(f"All done! Total time : {round(end - start, 3)}s")
