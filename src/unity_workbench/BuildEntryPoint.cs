using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;

namespace WorkbenchTools
{
    public static class BuildEntryPoint
    {
        public static void Build()
        {
            string path = Environment.GetEnvironmentVariable("WORKBENCH_BUILD_PATH");
            string receipt = Environment.GetEnvironmentVariable("WORKBENCH_BUILD_RECEIPT");
            var scenes = EditorBuildSettings.scenes.Where(scene => scene.enabled)
                .Select(scene => scene.path).ToArray();

            if (string.IsNullOrEmpty(path) || string.IsNullOrEmpty(receipt) || scenes.Length == 0)
                throw new InvalidOperationException("Set a build path and enable at least one scene.");

            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = scenes,
                locationPathName = path,
                target = EditorUserBuildSettings.activeBuildTarget,
                options = BuildOptions.None
            });

            if (report.summary.result != BuildResult.Succeeded)
                throw new InvalidOperationException($"Build result: {report.summary.result}");

            File.WriteAllText(receipt, path);
        }
    }
}
