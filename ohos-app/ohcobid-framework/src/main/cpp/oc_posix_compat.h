/*
 * POSIX socket 兼容层
 *
 * `native_server.c` 写的是标准 POSIX：socket / bind / listen / accept / poll / read / write。
 * 生产目标（OpenHarmony）本来就该这么写，不该为了宿主测试而变形。
 *
 * 但宿主是 Windows，没有 <sys/socket.h> 与 <poll.h>。所以这里做**名字映射**：
 * 把 POSIX 的名字宏到 Winsock 上，业务代码一个字不动。
 *
 * 为什么不做成函数而不是宏：宏是零成本的，而且不会因为签名细节（socklen_t vs int）
 * 在编译期吵架；出问题也只是替换失败，容易看出来。
 *
 * 注意：**只有宿主测试会进这个分支**。OHOS 构建走下面的 POSIX 分支，行为完全一样。
 */
#ifndef OHCOBID_POSIX_COMPAT_H
#define OHCOBID_POSIX_COMPAT_H

#ifdef _WIN32

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif

#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

/* fd 在 Winsock 里是 SOCKET（unsigned），而我们的代码里用 int 存。
 * 在 64 位 Windows 上 SOCKET 是 64 位，但取值都很小，截到 int 不会丢。
 * 这是**宿主测试专用**的假定；生产侧是真正的 int fd，没有这个问题。 */
#define OC_FD_TYPE int

#define close(fd) closesocket((SOCKET)(fd))
#define read(fd, buf, n) recv((SOCKET)(fd), (char *)(buf), (int)(n), 0)
#define write(fd, buf, n) send((SOCKET)(fd), (const char *)(buf), (int)(n), 0)
#define poll(fds, nfds, timeout) WSAPoll((fds), (nfds), (timeout))

/* poll 的事件位：winsock2.h 已经定义了 POLLRDNORM / POLLHUP / POLLERR，
 * 但**没有** POLLIN 之外的 nfds_t。补上类型，事件位沿用系统定义（不重复定义，
 * 否则 -Wmacro-redefined 会直接报错）。 */
typedef ULONG nfds_t;

#define usleep(usec) Sleep((DWORD)((usec) / 1000))
#define sleep(sec) Sleep((DWORD)((sec) * 1000))

typedef int socklen_t_oc;
#define socklen_t socklen_t_oc

/* Winsock 必须先初始化；用构造函数在 main 之前做完，测试代码不用管。 */
static inline void oc_wsa_init_once(void) {
    static int done = 0;
    if (!done) {
        WSADATA d;
        WSAStartup(MAKEWORD(2, 2), &d);
        done = 1;
    }
}

#define OHCOBID_NET_INIT() oc_wsa_init_once()

#else /* POSIX：OpenHarmony 与 Linux 宿主都走这里 */

#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#define OC_FD_TYPE int
#define OHCOBID_NET_INIT() ((void)0)

#endif /* _WIN32 */

#endif /* OHCOBID_POSIX_COMPAT_H */
