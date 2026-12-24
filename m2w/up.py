import os
import shutil
import sys
import traceback

from m2w.rest_api import RestApi
from m2w.rest_api.progress_manager import ProgressManager
from m2w.rest_api.rate_limiter import RateLimiter
from m2w.up_password import md_detect, up_password
from m2w.wp import wp_xmlrpc


async def up(
    path_markdown,
    path_legacy_json,
    domain,
    username,
    password,
    application_password,
    post_metadata,
    last_update_time_change=False,
    force_upload=False,
    verbose=True,
    rest_api=True,
    max_retries=10,
    timeout=None,
    rate_limit_enabled=True,
    request_delay=0.8,
    batch_size=10,
    batch_delay=3.0,
    max_429_retries=5,
    initial_backoff=2.0,
    progress_enabled=True,
    progress_file=None,
):
    """
    ### Description
    Upload or update markdown files to your WordPress site.
    """
    is_first_legacy_exist = os.path.exists(path_legacy_json)
    if is_first_legacy_exist:
        shutil.copyfile(path_legacy_json, path_legacy_json + "_temporary_old")

    if rest_api:
        if verbose:
            print("(ฅ´ω`ฅ) REST API Mode. Very safe!")

        rate_limiter = None
        if rate_limit_enabled:
            rate_limiter = RateLimiter(
                request_delay=request_delay,
                batch_size=batch_size,
                batch_delay=batch_delay,
                max_429_retries=max_429_retries,
                initial_backoff=initial_backoff,
                verbose=verbose,
            )

        progress_manager = None
        if progress_enabled:
            p_file = progress_file or os.path.join(
                os.path.dirname(os.path.abspath(path_legacy_json)),
                ".m2w_progress.json",
            )
            progress_manager = ProgressManager(
                progress_file=p_file,
                enabled=True,
                verbose=verbose,
            )

        rest = RestApi(
            url=domain,
            wp_username=username,
            wp_password=application_password,
            timeout=timeout,
            rate_limiter=rate_limiter,
            progress_manager=progress_manager,
        )
    else:
        if verbose:
            print("Σ( ° △ °|||)︴Legacy Password Mode. Not safe!")
        client = wp_xmlrpc(domain, username, password)

    res = md_detect(path_markdown, path_legacy_json, post_metadata, verbose=verbose)
    md_upload = res["new"]["article"] | res["new"]["littleTalk"]
    md_update = res["legacy"]["article"] | res["legacy"]["littleTalk"]

    shutil.copyfile(path_legacy_json, path_legacy_json + "_temporary_latest")
    if not is_first_legacy_exist:
        shutil.copyfile(path_legacy_json, path_legacy_json + "_temporary_old")

    if len(md_upload) > 0 or len(md_update) > 0:
        for retry in range(1):
            try:
                if rest_api:
                    await rest.upload_article(
                        md_message=res,
                        post_metadata=post_metadata,
                        verbose=verbose,
                        force_upload=force_upload,
                        last_update=last_update_time_change,
                    )
                else:
                    up_password(
                        client,
                        md_upload,
                        md_update,
                        post_metadata,
                        force_upload=force_upload,
                        verbose=verbose,
                    )
                if os.path.exists(path_legacy_json + "_temporary_latest"):
                    shutil.copyfile(path_legacy_json + "_temporary_latest", path_legacy_json)
                break
            except Exception as e:
                print("OOPS, the upload/update process failed!")
                print(f"Error: {e}")
                traceback.print_exc()
                if os.path.exists(path_legacy_json + "_temporary_old"):
                    shutil.copyfile(path_legacy_json + "_temporary_old", path_legacy_json)
                if retry < max_retries - 1:
                    print("Retrying...")
                    continue
                else:
                    print("Maximum retries exceeded. Exiting.")
                    sys.exit(0)
    else:
        if verbose:
            print("Without any new or changed legacy markdown files. Ignored.")
