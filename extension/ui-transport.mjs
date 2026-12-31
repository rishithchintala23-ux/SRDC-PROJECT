export const development = false;
export const send = (op, params) => chrome.runtime.sendMessage({op, params});
export function onState(listener) {
  chrome.runtime.onMessage.addListener((message, sender) => {
    if (sender.id === chrome.runtime.id && !sender.tab && message?.type === "srdc.session") {
      listener(message.state);
    }
  });
}
