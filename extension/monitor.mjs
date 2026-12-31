export function observeDownloads(downloads, storage) {
  let queue = Promise.resolve();
  downloads.onCreated.addListener(() => {
    queue = queue.then(async () => {
      const {downloadActivity} = await storage.get("downloadActivity");
      const count = Number.isSafeInteger(downloadActivity?.count) && downloadActivity.count >= 0
        ? Math.min(downloadActivity.count + 1, 999999) : 1;
      await storage.set({downloadActivity: {count, lastSeen: new Date().toISOString()}});
    }).catch(() => {});
    return queue;
  });
}
