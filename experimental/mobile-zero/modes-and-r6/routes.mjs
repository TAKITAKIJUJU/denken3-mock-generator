    if(url.pathname.startsWith("/test/r6-power/"))return r6_power(request,url);
    if(url.pathname.startsWith("/test/r6-law/"))return r6_law(request,url);
    if (!url.search && ["GET","HEAD"].includes(request.method)) {
      const n = /^\/test\/(zero|[123])\/(power|law)(\/?)$/.exec(url.pathname);
      if (n) {
        if (!n[3]) return new Response(null,{status:308,headers:{...common,Location:url.pathname+"/"}});
        const i = n[1] === "zero" ? 0 : Number(n[1]);
        const paper = n[2] === "power" ? [r6Pages_power,r6Policies_power] : [r6Pages_law,r6Policies_law];
        return new Response(request.method==="GET" ? paper[0][i] : null,{headers:{...common,
          "Content-Type":"text/html; charset=utf-8","Content-Security-Policy":paper[1][i]}});
      }
    }
