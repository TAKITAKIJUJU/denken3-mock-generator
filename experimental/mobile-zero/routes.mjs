    if (!url.search && ["GET","HEAD"].includes(request.method)) {
      const p = url.pathname;
      if (p === "/test/zero" || p === "/test/zero-compare" || /^\/test\/[123]$/.test(p))
        return new Response(null, {status:308,headers:{...common,Location:p+"/"}});
      const z = p === "/test/zero/" ? [zeroPast,zeroPastPolicy] :
        p === "/test/zero-compare/" ? [zeroSynthetic,zeroSyntheticPolicy] :
        /^\/test\/[123]\/$/.test(p) ? [zeroDesign,zeroDesignPolicy] : null;
      if (z) return new Response(request.method==="GET" ? z[0] : null,
        {headers:{...common,"Content-Type":"text/html; charset=utf-8","Content-Security-Policy":z[1]}});
      if (p === "/test/design-data") {
        const original = new URL("/test/past/bank",url);
        const testProof = request.headers.get("X-Native-Preview") || "";
        const decision = await pastCBT(new Request(original,{method:"HEAD",headers:{"X-Native-Preview":testProof}}),original);
        if (!decision.ok) return new Response(null,{status:404,headers:common});
        return new Response(request.method==="GET" ? JSON.stringify(JSON.parse(zeroPayload)) : null,
           {headers:{...common,"Content-Type":"application/json; charset=utf-8"}});
      }
    }
