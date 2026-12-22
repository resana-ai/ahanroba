export const KEY = "ahanroba-theme";
export const themeScript = `(()=>{try{var c=localStorage.getItem("${KEY}")||"dark";var d=c==="dark"||(c==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}})()`;
