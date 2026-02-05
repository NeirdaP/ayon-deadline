#!/usr/bin/env python3
import functools
import os
import shutil
import subprocess
import sys
import socket
import tempfile
import time
import typing
import json
import platform
import uuid
import re
from datetime import datetime

# /usr/bin/env python3
# -*- coding: utf-8 -*-
from Deadline.Plugins import DeadlinePlugin
from Deadline.Scripting import (
    SystemUtils,
    RepositoryUtils,
    ProcessUtils,
    StringUtils,
    SlaveUtils,
    PathUtils,
    FileUtils,
    DirectoryUtils
)


__version__ = "1.2.5"
VERSION_REGEX = re.compile(
    r"(?P<major>0|[1-9]\d*)"
    r"\.(?P<minor>0|[1-9]\d*)"
    r"\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[a-zA-Z\d\-.]*))?"
    r"(?:\+(?P<buildmetadata>[a-zA-Z\d\-.]*))?"
)

SMKS_PYTHON_PATH = r"R:\supamonks\production\homemade_softwares\smks_studio\smks_studio_home\python"
SERVER_PYTHON_DIR = r"\\supafiles.isi01.supamonks.lan\IT\DeploiementPuppet\c_software\python_folders\Python3KBR"
DEFAULT_PYTHON_DIR = r"C:\software\Python3KBR"


def big_print(title, *args):
    print("=" * 20)
    print("\t" + title, *args)
    print("=" * 20)


def file_modification_date(path):
    """
    http://stackoverflow.com/a/39501288/1709587
    return time in seconds
    """

    import os
    import platform

    if not os.path.exists(path):
        return 0
    if platform.system() == 'Windows':
        return os.path.getmtime(path)
    else:
        stat = os.stat(path)
        return stat.st_mtime


def activate_env(activate_script):
    import os
    import sys
    import site
    try:
        import pkg_resources  # get original pkg_resources
        import pkg_resources.extern  # get original pkg_resources
    except ImportError:
        pass

    bin_dir = os.path.abspath(os.path.join(activate_script, "..", ".."))
    # strip away the bin part from the __file__, plus the path separator

    os.environ["VIRTUAL_ENV"] = bin_dir  # virtual env is right above bin directory

    # add the virtual environments libraries to the host python import mechanism
    prev_length = len(sys.path)
    path = os.path.realpath(os.path.join(bin_dir, "Lib", "site-packages"))
    try:
        site.addsitedir(path.decode("utf-8"))
    except AttributeError:
        site.addsitedir(path)
    sys.path[:] = sys.path[prev_length:] + sys.path[0:prev_length]


def install_python_environment(deadline_plugin=None):
    """
    install python environment to run kabaret and add smks_studio to modules path
    :param DeadlinePlugin deadline_plugin:
    :return: smks_studio path
    """

    if deadline_plugin:
        log = deadline_plugin.LogInfo
    else:
        log = print

    log("==== INSTALL SMKS STUDIO =====")

    # install smks_studio path, if the job attribute SMKS_PYTHON_PATH is activated, then use it for
    # the installation --> useful for debugging
    smks_path = SMKS_PYTHON_PATH
    if deadline_plugin and deadline_plugin.GetPluginInfoEntryWithDefault("SmksPythonPath", ""):
        given_path = deadline_plugin.GetPluginInfoEntryWithDefault("SmksPythonPath", "")
        if os.path.isdir(given_path):
            smks_path = given_path
        for path in list(sys.path):
            if 'smks_studio' in path:
                sys.path.remove(path)

    log("Install python {}".format(smks_path))
    sys.path.append(smks_path)

    if not os.getenv("VIRTUAL_ENV"):  # if virtualenv has not been already installed
        # get python directory and use core virtualenv (without qt)
        python_dir = DEFAULT_PYTHON_DIR
        if not os.path.isdir(DEFAULT_PYTHON_DIR):
            python_dir = SERVER_PYTHON_DIR

        os.environ["PYTHONPATH"] = python_dir

        # activate_this is a python script coming from virtualenv which activate the environment

        virtual_env_path = os.path.join(python_dir, "core_env", "Scripts")
        activate_this = os.path.join(virtual_env_path, "activate_this.py")

        activate_env(activate_this)

    log("SMKS Studio installed from {}".format(smks_path))

    return smks_path


def raise_kabaret_error():
    raise RuntimeError("Cannot import Kabaret !")


class OpenPypeVersion:
    """Fake semver version class for OpenPype version purposes.

    The version
    """

    def __init__(self, major, minor, patch, prerelease, origin=None):
        self.major = major
        self.minor = minor
        self.patch = patch
        self.prerelease = prerelease

        is_valid = True
        if major is None or minor is None or patch is None:
            is_valid = False
        self.is_valid = is_valid

        if origin is None:
            base = "{}.{}.{}".format(str(major), str(minor), str(patch))
            if not prerelease:
                origin = base
            else:
                origin = "{}-{}".format(base, str(prerelease))

        self.origin = origin

    @classmethod
    def from_string(cls, version):
        """Create an object of version from string.

        Args:
            version (str): Version as a string.

        Returns:
            Union[OpenPypeVersion, None]: Version object if input is nonempty
                string otherwise None.
        """

        if not version:
            return None
        valid_parts = VERSION_REGEX.findall(version)
        if len(valid_parts) != 1:
            # Return invalid version with filled 'origin' attribute
            return cls(None, None, None, None, origin=str(version))

        # Unpack found version
        major, minor, patch, pre, post = valid_parts[0]
        prerelease = pre
        # Post release is not important anymore and should be considered as
        #   part of prerelease
        # - comparison is implemented to find suitable build and builds should
        #       never contain prerelease part so "not proper" parsing is
        #       acceptable for this use case.
        if post:
            prerelease = "{}+{}".format(pre, post)

        return cls(
            int(major), int(minor), int(patch), prerelease, origin=version
        )

    def has_compatible_release(self, other):
        """Version has compatible release as other version.

        Both major and minor versions must be exactly the same. In that case
        a build can be considered as release compatible with any version.

        Args:
            other (OpenPypeVersion): Other version.

        Returns:
            bool: Version is release compatible with other version.
        """

        if self.is_valid and other.is_valid:
            return self.major == other.major and self.minor == other.minor
        return False

    def __bool__(self):
        return self.is_valid

    def __repr__(self):
        return "<{} {}>".format(self.__class__.__name__, self.origin)

    def __eq__(self, other):
        if not isinstance(other, self.__class__):
            return self.origin == other
        return self.origin == other.origin

    def __lt__(self, other):
        if not isinstance(other, self.__class__):
            return None

        if not self.is_valid:
            return True

        if not other.is_valid:
            return False

        if self.origin == other.origin:
            return None

        same_major = self.major == other.major
        if not same_major:
            return self.major < other.major

        same_minor = self.minor == other.minor
        if not same_minor:
            return self.minor < other.minor

        same_patch = self.patch == other.patch
        if not same_patch:
            return self.patch < other.patch

        if not self.prerelease:
            return False

        if not other.prerelease:
            return True

        pres = [self.prerelease, other.prerelease]
        pres.sort()
        return pres[0] == self.prerelease


def get_openpype_version_from_path(path, build=True):
    """Get OpenPype version from provided path.
         path (str): Path to scan.
         build (bool, optional): Get only builds, not sources

    Returns:
        Union[OpenPypeVersion, None]: version of OpenPype if found.
    """

    # fix path for application bundle on macos
    if platform.system().lower() == "darwin":
        path = os.path.join(path, "MacOS")

    version_file = os.path.join(path, "openpype", "version.py")
    if not os.path.isfile(version_file):
        return None

    # skip if the version is not build
    exe = os.path.join(path, "openpype_console.exe")
    if platform.system().lower() in ["linux", "darwin"]:
        exe = os.path.join(path, "openpype_console")

    # if only builds are requested
    if build and not os.path.isfile(exe):  # noqa: E501
        print("   ! path is not a build: {}".format(path))
        return None

    version = {}
    with open(version_file, "r") as vf:
        exec(vf.read(), version)

    version_str = version.get("__version__")
    if version_str:
        return OpenPypeVersion.from_string(version_str)
    return None


def get_openpype_executable():
    """Return OpenPype Executable from Event Plug-in Settings"""
    config = RepositoryUtils.GetPluginConfig("OpenPype")
    exe_list = config.GetConfigEntryWithDefault("OpenPypeExecutable", "")
    dir_list = config.GetConfigEntryWithDefault(
        "OpenPypeInstallationDirs", "")

    # clean '\ ' for MacOS pasting
    if platform.system().lower() == "darwin":
        exe_list = exe_list.replace("\\ ", " ")
        dir_list = dir_list.replace("\\ ", " ")
    return exe_list, dir_list


def get_openpype_versions(dir_list):
    print(">>> Getting OpenPype executable ...")
    openpype_versions = []

    # special case of multiple install dirs
    for dir_list in dir_list.split(","):
        install_dir = DirectoryUtils.SearchDirectoryList(dir_list)
        if install_dir:
            print("--- Looking for OpenPype at: {}".format(install_dir))
            sub_dirs = [
                f.path for f in os.scandir(install_dir)
                if f.is_dir()
            ]
            for subdir in sub_dirs:
                version = get_openpype_version_from_path(subdir)
                if not version:
                    continue
                print("  - found: {} - {}".format(version, subdir))
                openpype_versions.append((version, subdir))
    return openpype_versions


def get_requested_openpype_executable(
        exe, dir_list, requested_version
):
    requested_version_obj = OpenPypeVersion.from_string(requested_version)
    if not requested_version_obj:
        print((
                  ">>> Requested version '{}' does not match version regex '{}'"
              ).format(requested_version, VERSION_REGEX))
        return None

    print((
              ">>> Scanning for compatible requested version {}"
          ).format(requested_version))
    openpype_versions = get_openpype_versions(dir_list)
    if not openpype_versions:
        return None

    # if looking for requested compatible version,
    # add the implicitly specified to the list too.
    if exe:
        exe_dir = os.path.dirname(exe)
        print("Looking for OpenPype at: {}".format(exe_dir))
        version = get_openpype_version_from_path(exe_dir)
        if version:
            print("  - found: {} - {}".format(version, exe_dir))
            openpype_versions.append((version, exe_dir))

    matching_item = None
    compatible_versions = []
    for version_item in openpype_versions:
        version, version_dir = version_item
        if requested_version_obj.has_compatible_release(version):
            compatible_versions.append(version_item)
            if version == requested_version_obj:
                # Store version item if version match exactly
                # - break if is found matching version
                matching_item = version_item
                break

    if not compatible_versions:
        return None

    compatible_versions.sort(key=lambda item: item[0])
    if matching_item:
        version, version_dir = matching_item
        print((
                  "*** Found exact match build version {} in {}"
              ).format(version_dir, version))

    else:
        version, version_dir = compatible_versions[-1]

        print((
                  "*** Latest compatible version found is {} in {}"
              ).format(version_dir, version))

    # create list of executables for different platform and let
    # Deadline decide.
    exe_list = [
        os.path.join(version_dir, "openpype_console.exe"),
        os.path.join(version_dir, "openpype_console"),
        os.path.join(version_dir, "MacOS", "openpype_console")
    ]
    return FileUtils.SearchFileList(";".join(exe_list))


def inject_openpype_environment(deadlinePlugin):
    """ Pull env vars from OpenPype and push them to rendering process.

        Used for correct paths, configuration from OpenPype etc.
    """
    job = deadlinePlugin.GetJob()

    print(">>> Injecting OpenPype environments ...")
    try:
        exe_list, dir_list = get_openpype_executable()
        exe = FileUtils.SearchFileList(exe_list)

        requested_version = job.GetJobEnvironmentKeyValue("OPENPYPE_VERSION")
        if requested_version:
            exe = get_requested_openpype_executable(
                exe, dir_list, requested_version
            )
            if exe is None:
                raise RuntimeError((
                                       "Cannot find compatible version available for version {}"
                                       " requested by the job. Please add it through plugin"
                                       " configuration in Deadline or install it to configured"
                                       " directory."
                                   ).format(requested_version))

        if not exe:
            raise RuntimeError((
                                   "OpenPype executable was not found in the semicolon "
                                   "separated list \"{}\"."
                                   "The path to the render executable can be configured"
                                   " from the Plugin Configuration in the Deadline Monitor."
                               ).format(";".join(exe_list)))

        print("--- OpenPype executable: {}".format(exe))

        # tempfile.TemporaryFile cannot be used because of locking
        temp_file_name = "{}_{}.json".format(
            datetime.utcnow().strftime("%Y%m%d%H%M%S%f"),
            str(uuid.uuid1())
        )
        export_url = os.path.join(tempfile.gettempdir(), temp_file_name)
        print(">>> Temporary path: {}".format(export_url))

        args = [
            "--headless",
            "extractenvironments",
            export_url
        ]

        add_kwargs = {
            "project": job.GetJobEnvironmentKeyValue("AVALON_PROJECT"),
            "asset": job.GetJobEnvironmentKeyValue("AVALON_ASSET"),
            "task": job.GetJobEnvironmentKeyValue("AVALON_TASK"),
            "app": job.GetJobEnvironmentKeyValue("AVALON_APP_NAME"),
            "envgroup": "farm"
        }

        # use legacy IS_TEST env var to mark automatic tests for OP
        if job.GetJobEnvironmentKeyValue("IS_TEST"):
            args.append("--automatic-tests")

        if all(add_kwargs.values()):
            for key, value in add_kwargs.items():
                args.extend(["--{}".format(key), value])
        else:
            raise RuntimeError((
                "Missing required env vars: AVALON_PROJECT, AVALON_ASSET,"
                " AVALON_TASK, AVALON_APP_NAME"
            ))

        openpype_mongo = job.GetJobEnvironmentKeyValue("OPENPYPE_MONGO")
        if openpype_mongo:
            # inject env var for OP extractenvironments
            # SetEnvironmentVariable is important, not SetProcessEnv...
            deadlinePlugin.SetEnvironmentVariable("OPENPYPE_MONGO",
                                                  openpype_mongo)

        if not os.environ.get("OPENPYPE_MONGO"):
            print(">>> Missing OPENPYPE_MONGO env var, process won't work")

        os.environ["AVALON_TIMEOUT"] = "5000"

        args_str = subprocess.list2cmdline(args)
        print(">>> Executing: {} {}".format(exe, args_str))
        process_exitcode = deadlinePlugin.RunProcess(
            exe, args_str, os.path.dirname(exe), -1
        )

        if process_exitcode != 0:
            raise RuntimeError(
                "Failed to run OpenPype process to extract environments."
            )

        print(">>> Loading file ...")
        with open(export_url) as fp:
            contents = json.load(fp)

        for key, value in contents.items():
            deadlinePlugin.SetProcessEnvironmentVariable(key, value)

        if "PATH" in contents:
            # Set os.environ[PATH] so studio settings' path entries
            # can be used to define search path for executables.
            print(f">>> Setting 'PATH' Environment to: {contents['PATH']}")
            os.environ["PATH"] = contents["PATH"]

        script_url = job.GetJobPluginInfoKeyValue("ScriptFilename")
        if script_url:
            script_url = script_url.format(**contents).replace("\\", "/")
            print(">>> Setting script path {}".format(script_url))
            job.SetJobPluginInfoKeyValue("ScriptFilename", script_url)

        print(">>> Removing temporary file")
        os.remove(export_url)

        print(">> Injection end.")
    except Exception as e:
        if hasattr(e, "output"):
            print(">>> Exception {}".format(e.output))
        import traceback
        print(traceback.format_exc())
        print("!!! Injection failed.")
        raise


def get_ayon_api_key_from_additional_servers(config, server):
    """Get AYON API key from the list of additional servers.

    The additional servers are configured on the DeadlineRepository AYON
    Plug-in settings using the `AyonAdditionalServerUrls` param. Each line
    represents a server URL with an API key, like:
        server1:port@APIKEY1
        server2:port@APIKEY2

    Returns:
        Optional[str]: If the server URL is found in the additional servers
            then return the API key for that server.

    """
    additional_servers: str = config.GetConfigEntryWithDefault(
        "AyonAdditionalServerUrls", "").strip()
    if not additional_servers:
        return

    if not isinstance(additional_servers, list):
        additional_servers = additional_servers.split(";")

    for line in additional_servers:
        line = line.strip()
        # Ignore empty lines
        if not line:
            continue

        # Log warning if additional server URL is misconfigured
        # without an API key
        if "@" not in line:
            print("Configured additional server URL lacks "
                  f"`@APIKEY` suffix: {line}")
            continue

        additional_server, api_key = line.split("@", 1)
        if additional_server == server:
            return api_key


def inject_ayon_environment(deadlinePlugin):
    """ Pull env vars from AYON and push them to rendering process.

        Used for correct paths, configuration from AYON etc.
    """
    job = deadlinePlugin.GetJob()

    print(">>> Injecting AYON environments ...")
    try:
        exe_list = get_ayon_executable()
        exe = FileUtils.SearchFileList(exe_list)

        if not exe:
            raise RuntimeError((
                                   "AYON executable was not found in the semicolon "
                                   "separated list \"{}\"."
                                   "The path to the render executable can be configured"
                                   " from the Plugin Configuration in the Deadline Monitor."
                               ).format(exe_list))

        print("--- AYON executable: {}".format(exe))

        ayon_bundle_name = job.GetJobEnvironmentKeyValue("AYON_BUNDLE_NAME")
        ayon_studio_bundle_name = job.GetJobEnvironmentKeyValue(
            "AYON_STUDIO_BUNDLE_NAME"
        )
        if not ayon_studio_bundle_name:
            ayon_studio_bundle_name = ayon_bundle_name

        if not ayon_studio_bundle_name:
            raise RuntimeError(
                "Missing env var in job properties AYON_STUDIO_BUNDLE_NAME"
            )

        config = RepositoryUtils.GetPluginConfig("Ayon")

        ayon_server_url = config.GetConfigEntryWithDefault("AyonServerUrl", "")
        ayon_api_key = config.GetConfigEntryWithDefault("AyonApiKey", "")
        job_ayon_server_url = job.GetJobEnvironmentKeyValue("AYON_SERVER_URL")
        job_ayon_api_key = job.GetJobEnvironmentKeyValue("AYON_API_KEY")

        # API key submitted with job environment will always take priority
        if job_ayon_api_key:
            ayon_api_key = job_ayon_api_key

        # Allow custom AYON API key per server URL if server URL is submitted
        # along with the job. The custom API keys can be configured on the
        # Deadline Repository AYON Plug-in settings, in the format of
        # `SERVER:PORT@APIKEY` per line.
        elif job_ayon_server_url and job_ayon_server_url != ayon_server_url:
            api_key = get_ayon_api_key_from_additional_servers(
                config, job_ayon_server_url)
            if api_key:
                ayon_api_key = api_key
            else:
                print(
                    "AYON Server URL submitted with job "
                    f"'{job_ayon_server_url}' has no API key defined "
                    "in AYON Deadline plugin configuration,"
                    " `Additional AYON Servers` section."
                    " Use Deadline monitor to modify the values."
                    "Falling back to `AYON API key` set in `AYON Credentials`"
                    " section of AYON plugin configuration."
                )
            ayon_server_url = job_ayon_server_url

        if not all([ayon_server_url, ayon_api_key]):
            raise RuntimeError((
                "Missing required values for server url and api key. "
                "Please fill in AYON Deadline plugin or provide by "
                "AYON_SERVER_URL and AYON_API_KEY"
            ))

        # tempfile.TemporaryFile cannot be used because of locking
        temp_file_name = "{}_{}.json".format(
            datetime.utcnow().strftime("%Y%m%d%H%M%S%f"),
            str(uuid.uuid1())
        )
        export_url = os.path.join(tempfile.gettempdir(), temp_file_name)
        print(">>> Temporary path: {}".format(export_url))

        add_kwargs = {
            "envgroup": "farm",
        }
        # Support backwards compatible keys
        for key, env_keys in (
                ("project", ["AYON_PROJECT_NAME", "AVALON_PROJECT"]),
                ("folder", ["AYON_FOLDER_PATH", "AVALON_ASSET"]),
                ("task", ["AYON_TASK_NAME", "AVALON_TASK"]),
                ("app", ["AYON_APP_NAME", "AVALON_APP_NAME"]),
        ):
            value = ""
            for env_key in env_keys:
                value = job.GetJobEnvironmentKeyValue(env_key)
                if value:
                    break
            add_kwargs[key] = value

        if not all(add_kwargs.values()):
            raise RuntimeError((
                "Missing required env vars: AYON_PROJECT_NAME,"
                " AYON_FOLDER_PATH, AYON_TASK_NAME, AYON_APP_NAME"
            ))

        # Use applications addon arguments
        # TODO validate if applications addon should be used
        args = [
            "--headless",
            "addon",
            "applications",
            "extractenvironments",
            export_url
        ]

        # staging requires passing argument
        # TODO could be removed when PR in ayon-core starts to fill
        #  'AYON_USE_STAGING' (https://github.com/ynput/ayon-core/pull/1130)
        #  - add requirement for "core>=1.1.1" to 'package.py' when removed
        settings_variant = job.GetJobEnvironmentKeyValue(
            "AYON_DEFAULT_SETTINGS_VARIANT"
        )
        if settings_variant == "staging":
            args.append("--use-staging")

        # Backwards compatibility for older versions
        legacy_args = [
            "--headless",
            "extractenvironments",
            export_url
        ]

        for key, value in add_kwargs.items():
            args.extend(["--{}".format(key), value])
            # Legacy arguments expect '--asset' instead of '--folder'
            if key == "folder":
                key = "asset"
            legacy_args.extend(["--{}".format(key), value])

        environment = {
            "AYON_SERVER_URL": ayon_server_url,
            "AYON_API_KEY": ayon_api_key,
            "AYON_BUNDLE_NAME": ayon_bundle_name,
        }

        for key in ("AYON_USE_STAGING", "AYON_IN_TESTS"):
            value = job.GetJobEnvironmentKeyValue(key)
            if value:
                environment[key] = value

        for env, val in environment.items():
            # Add the env var for the Render Plugin that is about to render
            deadlinePlugin.SetEnvironmentVariable(env, val)
            # Add the env var for current calls to `DeadlinePlugin.RunProcess`
            deadlinePlugin.SetProcessEnvironmentVariable(env, val)

        args_str = subprocess.list2cmdline(args)
        print(">>> Executing: {} {}".format(exe, args_str))
        process_exitcode = deadlinePlugin.RunProcess(
            exe, args_str, os.path.dirname(exe), -1
        )

        if process_exitcode != 0:
            print(
                "Failed to run AYON process to extract environments. Trying"
                " to use legacy arguments."
            )
            temp_export_path = f"{export_path}.tmp"
            with open(temp_export_path, "w"):
                pass
            try:
                _extract_environments(
                    ayon_server_url,
                    ayon_api_key,
                    ayon_studio_bundle_name,
                    ayon_bundle_name,
                    deadlinePlugin,
                    exe,
                    temp_export_path,
                    job
                )

        print(">>> Loading file ...")
        with open(export_url) as fp:
            contents = json.load(fp)

        for key, value in contents.items():
            deadlinePlugin.SetProcessEnvironmentVariable(key, value)

        if "PATH" in contents:
            # Set os.environ[PATH] so studio settings' path entries
            # can be used to define search path for executables.
            print(f">>> Setting 'PATH' Environment to: {contents['PATH']}")
            os.environ["PATH"] = contents["PATH"]

        script_url = job.GetJobPluginInfoKeyValue("ScriptFilename")
        if script_url:
            script_url = script_url.format(**contents).replace("\\", "/")
            print(">>> Setting script path {}".format(script_url))
            job.SetJobPluginInfoKeyValue("ScriptFilename", script_url)

        print(">>> Removing temporary file")
        os.remove(export_url)

        print(">> Injection end.")
    except Exception as e:
        if hasattr(e, "output"):
            print(">>> Exception {}".format(e.output))
        import traceback
        print(traceback.format_exc())
        print("!!! Injection failed.")
        raise


def _wait_for_in_progress(job, export_path):
    """Check if another worker started extractenvironments already.

    extractenvironments might be expensive operation, so first worker who
    starts doing it creates empty file before it. All other workers should
    wait until this file gets renamed to final name.
    Raises:
        (RuntimeError) if extraction takes more
            than EXTRACT_ENVIRONMENT_TIMEOUT seconds
    """
    export_in_progress_path = f"{export_path}.tmp"
    timeout = int(
        job.GetJobEnvironmentKeyValue("AYON_EXTRACT_ENVIRONMENT_TIMEOUT")
        or EXTRACT_ENVIRONMENT_TIMEOUT
    )
    while os.path.exists(export_in_progress_path):
        file_modified  = datetime.fromtimestamp(
            os.path.getmtime(export_in_progress_path)
        )
        date_diff = datetime.now() - file_modified
        if date_diff > timedelta(seconds=timeout):
            print(
                "Previous extract environment process stuck for "
                f"'{timeout}' sec. Starting it from scratch."
            )
            try:
                os.remove(export_in_progress_path)
                break
            except (OSError, PermissionError):
                raise RuntimeError(
                    f"Failed to remove progress file "
                    f"'{export_in_progress_path}'."
                )
        print("Extract environment process already triggered, waiting")
        sleep(2)


def _get_output_dir(job):
    """Look for output dir where metadata.json should be created also."""
    output_urls = ["OutputFilePath", "Output", "SceneFile"]
    for output in output_urls:
        output_value = job.GetJobPluginInfoKeyValue(output)
        if not output_value:
            continue
        if os.path.isdir(output_value):
            return output_value
        if os.path.isfile(output_value):
            return os.path.dirname(output_value)
        # Path does not exist yet, guess if is file based on extension
        _, ext = os.path.splitext(output_value)
        if ext:
            return os.path.dirname(output_value)

    raise RuntimeError(
        "Unable to find workfile location or"
        " location where files should be rendered.")


def _extract_environments(
    ayon_server_url,
    ayon_api_key,
    ayon_studio_bundle_name,
    ayon_bundle_name,
    deadlinePlugin,
    exe,
    export_path,
    job
):
    """Calls `applications.extractenvironments` cli to get farm based envs."""
    print(f">>> Extracting environments to: {export_path}")

    add_kwargs = {
        "envgroup": "farm",
        "project": job.GetJobEnvironmentKeyValue("AYON_PROJECT_NAME"),
        "folder": job.GetJobEnvironmentKeyValue("AYON_FOLDER_PATH"),
        "task": job.GetJobEnvironmentKeyValue("AYON_TASK_NAME"),
        "app": job.GetJobEnvironmentKeyValue("AYON_APP_NAME"),
    }
    if not all(add_kwargs.values()):
        raise RuntimeError(
            "Missing required env vars: AYON_PROJECT_NAME,"
            " AYON_FOLDER_PATH, AYON_TASK_NAME, AYON_APP_NAME"
        )

    # Use applications addon arguments
    # TODO validate if applications addon should be used
    args = [
        "--headless",
        "addon",
        "applications",
        "extractenvironments",
        export_path
    ]

    for key, value in add_kwargs.items():
        args.extend([f"--{key}", value])

    environment = {
        "AYON_SERVER_URL": ayon_server_url,
        "AYON_API_KEY": ayon_api_key,
        "AYON_STUDIO_BUNDLE_NAME": ayon_studio_bundle_name,
        "AYON_BUNDLE_NAME": ayon_bundle_name,
    }

    for key in ("AYON_USE_STAGING", "AYON_IN_TESTS"):
        value = job.GetJobEnvironmentKeyValue(key)
        if value:
            environment[key] = value

    for env, val in environment.items():
        # Add the env var for the Render Plugin that is about to render
        deadlinePlugin.SetEnvironmentVariable(env, val)
        # Add the env var for current calls to `DeadlinePlugin.RunProcess`
        deadlinePlugin.SetProcessEnvironmentVariable(env, val)

    args_str = subprocess.list2cmdline(args)
    print(f">>> Executing: {exe} {args_str}")
    _process_exitcode = deadlinePlugin.RunProcess(
        exe, args_str, os.path.dirname(exe), -1
    )
    if _process_exitcode != 0:
        raise RuntimeError(
            "AYON process to extract environments"
            f" exited with error code: {_process_exitcode}"
        )


def get_ayon_executable():
    """Return AYON Executable from Event Plug-in Settings

    Returns:
        list[str]: AYON executable paths.

    Raises:
        RuntimeError: When no path configured at all.

    """
    config = RepositoryUtils.GetPluginConfig("Ayon")
    exe_list = config.GetConfigEntryWithDefault("AyonExecutable", "")

    if not exe_list:
        raise RuntimeError(
            "Path to AYON executable not configured."
            "Please set it in AYON Deadline Plugin."
        )

    # clean '\ ' for MacOS pasting
    if platform.system().lower() == "darwin":
        exe_list = exe_list.replace("\\ ", " ")

    # Expand user paths
    expanded_paths = []
    for path in exe_list.split(";"):
        if path.startswith("~"):
            path = os.path.expanduser(path)
        expanded_paths.append(path)
    return ";".join(expanded_paths)


def inject_render_job_id(deadlinePlugin):
    """Inject dependency ids to publish process as env var for validation."""
    print(">>> Injecting render job id ...")
    job = deadlinePlugin.GetJob()

    dependency_ids = job.JobDependencyIDs
    print(">>> Dependency IDs: {}".format(dependency_ids))
    render_job_ids = ",".join(dependency_ids)

    deadlinePlugin.SetProcessEnvironmentVariable(
        "RENDER_JOB_IDS", render_job_ids
    )
    print(">>> Injection end.")


def __main__(deadline_plugin):
    """
    :param DeadlinePlugin deadline_plugin:
    """

    from FranticX.Processes import ManagedProcess

    job = deadline_plugin.GetJob()

    # KABARET
    if deadline_plugin.GetPluginInfoEntryWithDefault("SmksPythonPath", ""):

        deadline_plugin.DebugLogging = True  # optional, can be commented out

        deadline_plugin.LogInfo('SMKS INSTALL PYTHON ENVIRONMENT')
        smks_path = install_python_environment(deadline_plugin)

        try:
            from smks_studio.gui.app import SmksGuiSession
            from smks_studio.flow.common.dispatcher.deadline import DeadlineWorkerSession
        except ImportError as e:
            deadline_plugin.LogWarning("Cannot import kabaret: {}".format(e))

            deadline_plugin.WorkerSession = object()
            deadline_plugin._session = None
            deadline_plugin.session = raise_kabaret_error
            deadline_plugin.smks_path = smks_path
            return

        from kabaret.app.actors.flow import Flow
        from kabaret.app.actors.flow.actor import ProjectRegistryValueStore

        def session_getter(self):
            if not self._session:
                deadline_plugin._session = self.WorkerSession(self)
            return self._session

        machine = socket.gethostname().strip()
        print(machine, "omar" in machine.lower(), "103" in machine)

        print("Executing", "fsutil behavior set SymlinkEvaluation L2L:1 R2R:1 L2R:1 R2L:1")
        try:
            subprocess.check_call([
                "fsutil", "behavior", "set", "SymlinkEvaluation", "L2L:1", "R2R:1", "L2R:1", "R2L:1"
            ], shell=True)
        except subprocess.SubprocessError as e:
            print(e)

        deadline_plugin.WorkerSession = DeadlineWorkerSession
        deadline_plugin._session = None
        deadline_plugin.session = functools.partial(session_getter, deadline_plugin)
        deadline_plugin.smks_path = smks_path
        deadline_plugin.LogInfo("Kabaret Installed on {} !".format(deadline_plugin))

    # AYON
    if job.GetJobEnvironmentKeyValue("AYON_RENDER_JOB") or 
        job.GetJobEnvironmentKeyValue("AYON_PUBLISH_JOB") or
        job.GetJobEnvironmentKeyValue("AYON_REMOTE_PUBLISH"):

        print("*** GlobalJobPreload {} start ...".format(__version__))
        print(">>> Getting job ...")

        openpype_render_job = job.GetJobEnvironmentKeyValue(
            "OPENPYPE_RENDER_JOB")
        openpype_publish_job = job.GetJobEnvironmentKeyValue(
            "OPENPYPE_PUBLISH_JOB")
        openpype_remote_job = job.GetJobEnvironmentKeyValue(
            "OPENPYPE_REMOTE_PUBLISH")

        if openpype_publish_job == "1" and openpype_render_job == "1":
            raise RuntimeError(
                "Misconfiguration. Job couldn't be both render and publish."
            )

        if openpype_publish_job == "1":
            inject_render_job_id(deadline_plugin)
        if openpype_render_job == "1" or openpype_remote_job == "1":
            inject_openpype_environment(deadline_plugin)

        ayon_render_job = job.GetJobEnvironmentKeyValue("AYON_RENDER_JOB")
        ayon_publish_job = job.GetJobEnvironmentKeyValue("AYON_PUBLISH_JOB")
        ayon_remote_job = job.GetJobEnvironmentKeyValue("AYON_REMOTE_PUBLISH")

        if ayon_publish_job == "1" and ayon_render_job == "1":
            raise RuntimeError(
                "Misconfiguration. Job couldn't be both render and publish."
            )

        if ayon_publish_job == "1":
            inject_render_job_id(deadline_plugin)
        if ayon_render_job == "1" or ayon_remote_job == "1":
            inject_ayon_environment(deadline_plugin)