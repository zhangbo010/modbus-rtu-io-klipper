/**
 * 在 Mainsail（Vue2 + vue-router 3）内注册 /rs485-io 路由，iframe 嵌入 RS485 控制页，
 * 使侧边栏与顶栏保留。需在 mainsail/index.html 中于主 bundle 之后引入本脚本。
 */
(function () {
  var IFRAME_SRC = "/rs485/rs485_io_panel.html";

  function getRouter() {
    var el = document.getElementById("app");
    if (!el || !el.__vue__) return null;
    var vm = el.__vue__;
    return (vm.$root && vm.$root.$router) || vm.$router || null;
  }

  var attempts = 0;
  var maxAttempts = 600;

  function patch() {
    var router = getRouter();
    if (!router) {
      attempts++;
      if (attempts < maxAttempts) requestAnimationFrame(patch);
      return;
    }
    if (router._rs485IoEmbedded) return;
    router._rs485IoEmbedded = true;

    router.addRoutes([
      {
        path: "/rs485-io",
        name: "rs485-io-embed",
        component: {
          render: function (h) {
            return h("iframe", {
              attrs: { src: IFRAME_SRC, title: "RS485 IO" },
              style: {
                width: "100%",
                height: "calc(var(--app-height, 100vh) - 96px)",
                border: "none",
                display: "block",
                verticalAlign: "top",
              },
            });
          },
        },
      },
    ]);

    function rematch() {
      if (router.currentRoute && router.currentRoute.path === "/rs485-io") {
        router.replace("/rs485-io");
      }
    }

    if (typeof router.onReady === "function") {
      router.onReady(rematch);
    } else {
      rematch();
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", patch);
  } else {
    patch();
  }
})();
