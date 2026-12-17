import { defineConfig } from "@lingui/cli";
import { formatter } from "@lingui/format-po";

// English text is the message id (as in the Python catalogue); French in locale/fr/messages.po.
export default defineConfig({
  sourceLocale: "en",
  locales: ["en", "fr"],
  catalogs: [{ path: "<rootDir>/locale/{locale}/messages", include: ["src"], exclude: ["**/*.test.*"] }],
  format: formatter({ origins: false, lineNumbers: false }),
  orderBy: "messageId",
});
