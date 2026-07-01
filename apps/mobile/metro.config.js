const path = require("path");
const fs = require("fs");
const { getDefaultConfig } = require("expo/metro-config");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "../..");

const config = getDefaultConfig(projectRoot);

config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];

if (mobileEnvValue("EXPO_PUBLIC_BLOB_FACE_RENDERER") === "none") {
  config.resolver.extraNodeModules = {
    ...config.resolver.extraNodeModules,
    "@rive-app/react-native": path.resolve(
      projectRoot,
      "src/shims/rive-app-react-native"
    ),
  };
}

module.exports = config;

function mobileEnvValue(name) {
  if (process.env[name]) {
    return process.env[name].trim().toLowerCase();
  }

  for (const fileName of [".env.local", ".env"]) {
    const envPath = path.join(projectRoot, fileName);
    if (!fs.existsSync(envPath)) {
      continue;
    }

    const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) {
        continue;
      }

      const [key, ...rest] = trimmed.split("=");
      if (key.trim() !== name) {
        continue;
      }

      return rest.join("=").trim().replace(/^["']|["']$/g, "").toLowerCase();
    }
  }

  return "";
}
