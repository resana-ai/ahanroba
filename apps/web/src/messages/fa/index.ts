import campaigns from "./campaigns.json";
import compliance from "./compliance.json";
import core from "./core.json";
import home from "./home.json";
import imports from "./imports.json";
import inbox from "./inbox.json";
import login from "./login.json";
import missions from "./missions.json";
import pools from "./pools.json";
import prefs from "./prefs.json";
import reports from "./reports.json";
import search from "./search.json";
import settings from "./settings.json";
import talent from "./talent.json";

const messages = {
  ...core,
  ...login,
  ...home,
  ...talent,
  ...search,
  ...pools,
  ...campaigns,
  ...inbox,
  ...missions,
  ...imports,
  ...compliance,
  ...reports,
  ...settings,
  ...prefs,
};

export default messages;
