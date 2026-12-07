module.exports=[(()=>{"use strict";return["[turbopack-node]/compiled/stacktrace-parser/index.js [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([
    "parse",
    ()=>parse
]);
if (typeof __nccwpck_require__ !== "undefined") __nccwpck_require__.ab = ("TURBOPACK compile-time value", "/ROOT/compiled/stacktrace-parser") + "/";
var n = "<unknown>";
function parse(e) {
    var r = e.split("\n");
    return r.reduce(function(e, r) {
        var n = parseChrome(r) || parseWinjs(r) || parseGecko(r) || parseNode(r) || parseJSC(r);
        if (n) {
            e.push(n);
        }
        return e;
    }, []);
}
var a = /^\s*at (.*?) ?\(((?:file|https?|blob|chrome-extension|native|eval|webpack|<anonymous>|\/|[a-z]:\\|\\\\).*?)(?::(\d+))?(?::(\d+))?\)?\s*$/i;
var l = /\((\S*)(?::(\d+))(?::(\d+))\)/;
function parseChrome(e) {
    var r = a.exec(e);
    if (!r) {
        return null;
    }
    var u = r[2] && r[2].indexOf("native") === 0;
    var t = r[2] && r[2].indexOf("eval") === 0;
    var i = l.exec(r[2]);
    if (t && i != null) {
        r[2] = i[1];
        r[3] = i[2];
        r[4] = i[3];
    }
    return {
        file: !u ? r[2] : null,
        methodName: r[1] || n,
        arguments: u ? [
            r[2]
        ] : [],
        lineNumber: r[3] ? +r[3] : null,
        column: r[4] ? +r[4] : null
    };
}
var u = /^\s*at (?:((?:\[object object\])?.+) )?\(?((?:file|ms-appx|https?|webpack|blob):.*?):(\d+)(?::(\d+))?\)?\s*$/i;
function parseWinjs(e) {
    var r = u.exec(e);
    if (!r) {
        return null;
    }
    return {
        file: r[2],
        methodName: r[1] || n,
        arguments: [],
        lineNumber: +r[3],
        column: r[4] ? +r[4] : null
    };
}
var t = /^\s*(.*?)(?:\((.*?)\))?(?:^|@)((?:file|https?|blob|chrome|webpack|resource|\[native).*?|[^@]*bundle)(?::(\d+))?(?::(\d+))?\s*$/i;
var i = /(\S+) line (\d+)(?: > eval line \d+)* > eval/i;
function parseGecko(e) {
    var r = t.exec(e);
    if (!r) {
        return null;
    }
    var a = r[3] && r[3].indexOf(" > eval") > -1;
    var l = i.exec(r[3]);
    if (a && l != null) {
        r[3] = l[1];
        r[4] = l[2];
        r[5] = null;
    }
    return {
        file: r[3],
        methodName: r[1] || n,
        arguments: r[2] ? r[2].split(",") : [],
        lineNumber: r[4] ? +r[4] : null,
        column: r[5] ? +r[5] : null
    };
}
var s = /^\s*(?:([^@]*)(?:\((.*?)\))?@)?(\S.*?):(\d+)(?::(\d+))?\s*$/i;
function parseJSC(e) {
    var r = s.exec(e);
    if (!r) {
        return null;
    }
    return {
        file: r[3],
        methodName: r[1] || n,
        arguments: [],
        lineNumber: +r[4],
        column: r[5] ? +r[5] : null
    };
}
var o = /^\s*at (?:((?:\[object object\])?[^\\/]+(?: \[as \S+\])?) )?\(?(.*?):(\d+)(?::(\d+))?\)?\s*$/i;
function parseNode(e) {
    var r = o.exec(e);
    if (!r) {
        return null;
    }
    return {
        file: r[2],
        methodName: r[1] || n,
        arguments: [],
        lineNumber: +r[3],
        column: r[4] ? +r[4] : null
    };
}
}),"[turbopack-node]/error.ts [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([
    "default",
    ()=>isError,
    "getProperError",
    ()=>getProperError,
    "structuredError",
    ()=>structuredError
]);
var __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$compiled$2f$stacktrace$2d$parser$2f$index$2e$js__$5b$webpack_loaders$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[turbopack-node]/compiled/stacktrace-parser/index.js [webpack_loaders] (ecmascript)");
;
function isError(err) {
    return typeof err === 'object' && err !== null && 'name' in err && 'message' in err;
}
function getProperError(err) {
    if (isError(err)) {
        return err;
    }
    if ("TURBOPACK compile-time truthy", 1) {
        // Provide a better error message for cases where `throw undefined`
        // is called in development
        if (typeof err === 'undefined') {
            return new Error('`undefined` was thrown instead of a real error');
        }
        if (err === null) {
            return new Error('`null` was thrown instead of a real error');
        }
    }
    return new Error(isPlainObject(err) ? JSON.stringify(err) : err + '');
}
function getObjectClassLabel(value) {
    return Object.prototype.toString.call(value);
}
function isPlainObject(value) {
    if (getObjectClassLabel(value) !== '[object Object]') {
        return false;
    }
    const prototype = Object.getPrototypeOf(value);
    /**
   * this used to be previously:
   *
   * `return prototype === null || prototype === Object.prototype`
   *
   * but Edge Runtime expose Object from vm, being that kind of type-checking wrongly fail.
   *
   * It was changed to the current implementation since it's resilient to serialization.
   */ return prototype === null || prototype.hasOwnProperty('isPrototypeOf');
}
function structuredError(e) {
    e = getProperError(e);
    return {
        name: e.name,
        message: e.message,
        stack: typeof e.stack === 'string' ? (0, __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$compiled$2f$stacktrace$2d$parser$2f$index$2e$js__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["parse"])(e.stack) : [],
        cause: e.cause ? structuredError(getProperError(e.cause)) : undefined
    };
}
}),"[turbopack-node]/worker_thread/evaluate.ts [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([
    "run",
    ()=>run
]);
var __TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__ = __turbopack_context__.i("[externals]/worker_threads [external] (worker_threads, cjs)");
var __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$error$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[turbopack-node]/error.ts [webpack_loaders] (ecmascript)");
var __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[turbopack-node]/worker_thread/taskChannel.ts [webpack_loaders] (ecmascript)");
;
;
;
if (!__TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["workerData"].hasOwnProperty('bindingPath')) {
    throw new Error('bindingPath not set in loader worker thread');
}
const binding = require(/* turbopackIgnore: true */ __TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["workerData"].bindingPath);
binding.workerCreated(__TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["threadId"]);
const run = async (moduleFactory)=>{
    let getValue;
    let isRunning = false;
    const queue = [];
    const run = async (taskId, args)=>{
        try {
            if (typeof getValue !== 'function') {
                const module = await moduleFactory();
                if (typeof module.init === 'function') {
                    await module.init();
                }
                getValue = module.default;
            }
            const value = await getValue(new __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TaskChannel"](binding, taskId), ...args);
            await binding.sendTaskMessage({
                taskId,
                data: __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TEXT_ENCODER"].encode(JSON.stringify({
                    type: 'end',
                    data: value === undefined ? undefined : JSON.stringify(value),
                    duration: 0
                }))
            });
        } catch (err) {
            await binding.sendTaskMessage({
                taskId,
                data: __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TEXT_ENCODER"].encode(JSON.stringify({
                    type: 'error',
                    ...(0, __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$error$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["structuredError"])(err)
                }))
            });
        }
        if (queue.length > 0) {
            const next = queue.shift();
            run(next.taskId, next.args);
        } else {
            isRunning = false;
        }
    };
    while(true){
        const { taskId, data: msg_data } = await binding.recvTaskMessageInWorker(__TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["threadId"]);
        const msg_str = __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TEXT_DECODER"].decode(msg_data);
        const msg = JSON.parse(msg_str);
        switch(msg.type){
            case 'evaluate':
                {
                    if (!isRunning) {
                        isRunning = true;
                        run(taskId, msg.args);
                    } else {
                        queue.push({
                            taskId,
                            args: msg.args
                        });
                    }
                    break;
                }
            case 'result':
                {
                    const request = __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TaskChannel"].requests.get(msg.id);
                    if (request) {
                        __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$taskChannel$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["TaskChannel"].requests.delete(msg.id);
                        if (msg.error) {
                            // Need to reject at next macro task queue, because some rejection callbacks is not registered when executing to here,
                            // that will cause the error be propergated to schedule thread, then causing panic.
                            // The situation always happen when using sass-loader, it will try to resolve many posible dependencies,
                            // some of them may fail with error.
                            setTimeout(()=>request.reject(new Error(msg.error)), 0);
                        } else {
                            request.resolve(msg.data);
                        }
                    }
                    break;
                }
            default:
                {
                    console.error('unexpected message type', msg.type);
                }
        }
    }
};
}),"[turbopack-node]/worker_thread/evaluate.ts/evaluate.js { INNER => \"[turbopack-node]/transforms/webpack-loaders.ts [webpack_loaders] (ecmascript)\", RUNTIME => \"[turbopack-node]/worker_thread/evaluate.ts [webpack_loaders] (ecmascript)\" } [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([]);
var __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$evaluate$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[turbopack-node]/worker_thread/evaluate.ts [webpack_loaders] (ecmascript)");
;
(0, __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$worker_thread$2f$evaluate$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["run"])(()=>__turbopack_context__.A("[turbopack-node]/transforms/webpack-loaders.ts [webpack_loaders] (ecmascript, async loader)"));
}),"[turbopack-node]/worker_thread/globals.ts [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([]);
var __TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__ = __turbopack_context__.i("[externals]/worker_threads [external] (worker_threads, cjs)");
;
// We override the `cwd` in workers. Every worker thread gets an isolated
// `process` object, so this mutation is safe.
if (!__TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["workerData"].hasOwnProperty('cwd')) {
    throw new Error('cwd not set in loader worker thread');
}
process.cwd = ()=>__TURBOPACK__imported__module__$5b$externals$5d2f$worker_threads__$5b$external$5d$__$28$worker_threads$2c$__cjs$29$__["workerData"].cwd;
// @ts-ignore
process.turbopack = {};
}),"[turbopack-node]/worker_thread/taskChannel.ts [webpack_loaders] (ecmascript)",((__turbopack_context__) => {


__turbopack_context__.s([
    "TEXT_DECODER",
    ()=>TEXT_DECODER,
    "TEXT_ENCODER",
    ()=>TEXT_ENCODER,
    "TaskChannel",
    ()=>TaskChannel
]);
var __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$error$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[turbopack-node]/error.ts [webpack_loaders] (ecmascript)");
;
const TEXT_ENCODER = new TextEncoder();
const TEXT_DECODER = new TextDecoder();
class TaskChannel {
    binding;
    taskId;
    static nextId = 1;
    static requests = new Map();
    constructor(binding, taskId){
        this.binding = binding;
        this.taskId = taskId;
    }
    async sendInfo(message) {
        return await this.binding.sendTaskMessage({
            taskId: this.taskId,
            data: TEXT_ENCODER.encode(JSON.stringify({
                type: 'info',
                data: message
            }))
        });
    }
    async sendRequest(message) {
        const id = TaskChannel.nextId++;
        let resolve, reject;
        const promise = new Promise((res, rej)=>{
            resolve = res;
            reject = rej;
        });
        TaskChannel.requests.set(id, {
            resolve,
            reject
        });
        // sendTaskMessage used to be async, but ran into issues with
        // napi-rs#3357.
        // Now we send this message sync.
        // But the resolve still happens async.
        this.binding.sendTaskMessage({
            taskId: this.taskId,
            data: TEXT_ENCODER.encode(JSON.stringify({
                type: 'request',
                id,
                data: message
            }))
        });
        return await promise;
    }
    async sendError(error) {
        try {
            await this.binding.sendTaskMessage({
                taskId: this.taskId,
                data: TEXT_ENCODER.encode(JSON.stringify({
                    type: 'error',
                    ...(0, __TURBOPACK__imported__module__$5b$turbopack$2d$node$5d2f$error$2e$ts__$5b$webpack_loaders$5d$__$28$ecmascript$29$__["structuredError"])(error)
                }))
            });
        } catch (err) {
            // There's nothing we can do about errors that happen after this point, we can't tell anyone
            // about them.
            console.error('failed to send error back to rust:', err);
        }
    }
}
})]})(),"[externals]/worker_threads [external] (worker_threads, cjs)",((__turbopack_context__, module, exports) => {

var mod = __turbopack_context__.x("worker_threads", () => require("worker_threads"));

module.exports = mod;
})];

//# sourceMappingURL=%5Broot-of-the-server%5D__0uuna1ekahysh._.js.map