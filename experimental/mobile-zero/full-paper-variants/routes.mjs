    if (!url.search && ["GET","HEAD"].includes(request.method)) {
      const compare = /^\/test\/([123])\/$/.exec(url.pathname);
      if (compare) {
        return new Response(request.method === "GET" ? thirdFullViews[Number(compare[1])-1] : null,
          {headers:{...common,"Content-Type":"text/html; charset=utf-8","Content-Security-Policy":thirdFullPolicy}});
      }
      if (url.pathname === "/test/design-study/") {
        return new Response(request.method === "GET" ? zeroDesign : null,
          {headers:{...common,"Content-Type":"text/html; charset=utf-8","Content-Security-Policy":zeroDesignPolicy}});
      }
    }
