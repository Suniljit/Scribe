// One file per feature. Add a call or a type to its feature's file, not here.
import { appApi } from "./app";
import { settingsApi } from "./settings";
import { recordingsApi } from "./recordings";
import { meetingsApi } from "./meetings";
import { transcriptsApi } from "./transcripts";
import { summariesApi } from "./summaries";
import { todosApi } from "./todos";

export { API_BASE } from "./http";
export type * from "./app";
export type * from "./settings";
export type * from "./recordings";
export type * from "./meetings";
export type * from "./transcripts";
export type * from "./summaries";
export type * from "./todos";

export const api = {
  ...appApi,
  ...settingsApi,
  ...recordingsApi,
  ...meetingsApi,
  ...transcriptsApi,
  ...summariesApi,
  ...todosApi,
};
